import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
import decider as C
from training.policy import new_residual_model,model_fingerprint,validate_model

class ReadyCallTests(unittest.TestCase):
    def row(self,ready=True):
        rows=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261113-goal90/ready_call_audit.json').read_text(encoding='utf8'))
        return next(r for r in rows if r['before_shanten']==1 and any(o['shanten']==0 for o in r['after_options'])==ready
            and '七对' in r['response'].get('reason',''))
    def body(self,row):return {'state':copy.deepcopy(row['state']),'available':row['pending']}
    def model(self):
        m=new_residual_model('test');m.update(call_profile='ready_speed_v1',call_max_risk=.25)
        return m
    def test_preference_can_override_only_for_immediate_live_ready(self):
        r=self.row();args=[r[k] for k in ('hand','meld_k','pending','ptile','state','offer_source')]
        self.assertEqual(C._try_peng(*args)['action_type'],'guo')
        self.assertEqual(C._try_peng(*args,prefer_ready=True)['action_type'],'peng')
        r=self.row(False);args=[r[k] for k in ('hand','meld_k','pending','ptile','state','offer_source')]
        self.assertEqual(C._try_peng(*args,prefer_ready=True)['action_type'],'guo')
    def test_real_response_path_accepts_safe_ready_preview_and_keeps_training_private(self):
        r=self.row();context={'model':self.model(),'status':{},'_trajectory':[],'_training_rng':object(),'_stats':{}}
        preview={'action_type':'discard','tile_label':'Tile(wan,1)','analysis':{'shanten':0,'danger':{'Tile(wan,1)':.1}}}
        with patch.object(C,'decide_discard',return_value=preview) as future:
            result=C._decide_state(self.body(r),rl_context=context)
        self.assertEqual(result['action_type'],'peng')
        self.assertTrue(result['ready_call_profile'])
        self.assertNotIn('_training_rng',future.call_args.kwargs['rl_context'])
        self.assertNotIn('_trajectory',future.call_args.kwargs['rl_context'])
        self.assertEqual(context['_trajectory'],[])
    def test_high_risk_or_not_ready_preview_keeps_original_pass(self):
        for shanten,risk in [(0,.8),(1,.1)]:
            preview={'action_type':'discard','tile_label':'Tile(wan,1)','analysis':{'shanten':shanten,'danger':{'Tile(wan,1)':risk}}}
            with patch.object(C,'decide_discard',return_value=preview):
                result=C._decide_state(self.body(self.row()),rl_context={'model':self.model(),'status':{}})
            self.assertEqual(result['action_type'],'guo')
    def test_fourteen_tile_offer_is_normalized_before_preview(self):
        r=self.row();body=self.body(r)
        body['state']['hand'].append({'suit':r['ptile']//9,'rank':r['ptile']%9+1})
        preview={'action_type':'discard','tile_label':'Tile(wan,1)','analysis':{'shanten':0,'danger':{'Tile(wan,1)':.1}}}
        with patch.object(C,'decide_discard',return_value=preview) as future:
            result=C._decide_state(body,rl_context={'model':self.model(),'status':{}})
        self.assertEqual(result['action_type'],'peng')
        self.assertEqual(len(future.call_args.args[0])+3*future.call_args.args[1],14)
    def test_call_only_profile_has_whole_policy_change_counter(self):
        from training.runner import live_baseline_action
        from srv import decider as wire_decider
        r=self.row();stats={}
        preview={'action_type':'discard','tile_label':'Tile(wan,1)','analysis':{'shanten':0,'danger':{'Tile(wan,1)':.1}}}
        with patch.object(wire_decider,'decide_discard',return_value=preview):
            result=live_baseline_action(self.body(r),[{'type':'peng','tile':r['ptile']},{'type':'guo'}],model=self.model(),stats=stats)
        self.assertEqual(result['type'],'peng')
        self.assertEqual(stats.get('profile_changed'),1)
    def test_call_metadata_is_validated(self):
        for profile,risk in [('bad',.25),('ready_speed_v1',-1),('ready_speed_v1',1),('ready_speed_v1','0.2')]:
            m=self.model();m.update(call_profile=profile,call_max_risk=risk);m['fingerprint']=model_fingerprint(m)
            with self.subTest(profile=profile,risk=risk),self.assertRaises(ValueError):validate_model(m)
    def test_actual_training_discard_cannot_sample_above_cap_when_safe_ready_exists(self):
        import random
        import defense as D
        import infer as I
        from training.policy import extract_features
        hand=[6,7,7,13,14,14,15,15,16,17,17]
        state={'hand':[{'suit':c//9,'rank':c%9+1} for c in hand],
            'melds':[{'type':'peng','tiles':[{'suit':0,'rank':4}]*3}],
            'my_index':0,'dingque_suit':2,'is_my_turn':True,'remaining_tiles':40,'discards':{},'opponent_melds':{}}
        m=self.model()
        a=extract_features({'state':state},{'type':'discard','tile':6});b=extract_features({'state':state},{'type':'discard','tile':7})
        delta=[y-x for x,y in zip(a,b)];norm=sum(x*x for x in delta)
        m['weights']=[x*2.5/norm for x in delta]
        def danger(state,my_index,candidates=None,**kwargs):return {c:({6:.1,7:.4}.get(c,0.)) for c in candidates}
        def inferred(state,my_index,candidates=None):return {c:({6:.1,7:.4}.get(c,0.)/3.2) for c in candidates}
        with patch.object(D,'danger_table',side_effect=danger),patch.object(D,'threat_level',return_value=0),patch.object(I,'infer_all',return_value={}),patch.object(I,'deal_in_risk',side_effect=inferred):
            context={'model':m,'status':{},'_training_rng':random.Random(0),'_trajectory':[]}
            r=C.decide_discard(hand,1,state,['discard'],rl_context=context,request={'state':state})
        self.assertLessEqual(r['analysis']['danger'][r['tile_label']],.25)

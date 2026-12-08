import copy
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np


class CandidatePolicyTests(unittest.TestCase):
    def api(self):
        from training import candidate_policy
        return candidate_policy

    def fixture(self):
        from training.environment import tile
        obs={'state':{'my_index':0,'hand':[tile(c) for c in [0,0,1,2,3,4,5,9,9,10,11,12,13,14]],
             'melds':[],'dingque':2,'dingque_suits':[2,0,1,2],'discards':[[],[],[],[]],
             'opponent_melds':[[],[],[],[]],'remaining_tiles':40,'stage':'discard','is_my_turn':True},
             'available':['discard'],'teacher_analysis':{'decision_candidates':[
                 {'tile':'Tile(wan,1)','shanten':1,'live_outs':12,'wait_value':2,'relative_risk':0.,'score':.7},
                 {'tile':'Tile(tong,1)','shanten':1,'live_outs':11,'wait_value':2,'relative_risk':.02,'score':.68}]}}
        return obs,[{'type':'discard','tile':c} for c in (0,9,1)]

    def test_optional_teacher_response_uses_one_call_and_does_not_mutate_inputs(self):
        from training.runner import live_baseline_action
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
        from srv import decider
        obs,actions=self.fixture();before=copy.deepcopy(obs)
        reply={'action_type':'discard','tile_label':'Tile(wan,1)','analysis':{'decision_candidates':[{'tile':'Tile(wan,1)','live_outs':12}]}}
        with patch.object(decider,'decide_state',return_value=reply) as call:
            action,response=live_baseline_action(obs,actions,with_response=True)
        self.assertEqual(action,actions[0]);self.assertEqual(response,reply)
        self.assertEqual(call.call_count,1);self.assertEqual(obs,before)

    def test_public_fields_append_features_with_missing_zero_masks(self):
        P=self.api();obs,actions=self.fixture()
        vector=P.encode_action(obs,actions[0],True)
        self.assertEqual(vector.shape,(P.ACTION_DIM,))
        self.assertEqual(vector[P.BASE_DIM+P.EXTRA_FEATURES.index('risk_known')],1.)
        self.assertEqual(vector[P.BASE_DIM+P.EXTRA_FEATURES.index('relative_risk')],0.)
        del obs['teacher_analysis']['decision_candidates'][0]['relative_risk']
        missing=P.encode_action(obs,actions[0],True)
        self.assertEqual(missing[P.BASE_DIM+P.EXTRA_FEATURES.index('risk_known')],0.)

    def test_zero_residual_keeps_teacher_but_samples_comparable_candidates(self):
        P=self.api();obs,actions=self.fixture();model=P.new_model('rules')
        p,_,r=P.distribution(model,obs,actions,0)
        self.assertEqual(int(p.argmax()),0)
        self.assertGreater(p[1],10*p[2]);self.assertTrue((p>0).all())
        self.assertIn('prior',r)
        obs['state'].update(hands=[[0]*13]*4,wall=[1]*30)
        obs['teacher_analysis'].update(hidden_hands=[[0]*13]*4,future_draws=[1,2,3])
        q,_,_=P.distribution(model,obs,actions,0);np.testing.assert_array_equal(p,q)

    def test_conversion_preserves_event_heads_duals_lineage_and_resets_actor_output(self):
        P=self.api();from training import constraint_policy as C
        base=C.new_model('rules',hidden=8);base['params']['actor_out'][:]=.4
        base['constraints'].update(hu_weight=1.5,dealin_weight=1.25,updates=16)
        base['training'].update(episodes=256,train_seeds=[1,2,3],source_sha256='a'*64)
        model=P.from_pretrained(base)
        self.assertEqual(model['training']['episodes'],0)
        self.assertEqual(model['training']['pretraining']['episodes'],256)
        self.assertEqual(model['training']['train_seeds'],[1,2,3])
        np.testing.assert_array_equal(model['params']['value_out'],base['params']['value_out'])
        self.assertTrue((model['params']['actor_out']==0).all())
        self.assertTrue((model['params']['actor_action'][P.BASE_DIM:]==0).all())
        self.assertEqual(model['constraints']['hu_weight'],1.5)
        self.assertNotIn('optimizer_state',model)

    def test_feature_and_fixed_prior_gradients_and_checkpoint(self):
        P=self.api();obs,actions=self.fixture();model=P.new_model('rules',hidden=4)
        model['params']['actor_out'][:]=.08
        probs,values,r=P.distribution(model,obs,actions,0);r['chosen']=1
        g=P.gradients(model,[([r],1,0)]);index=(P.BASE_DIM+P.EXTRA_FEATURES.index('live_outs'),0)
        old=model['params']['actor_action'][index];eps=1e-5;adv=(1-values[0])+values[1]
        def loss(w):
            model['params']['actor_action'][index]=w
            return -adv*np.log(P.distribution(model,obs,actions,0)[0][1])
        numerical=(loss(old+eps)-loss(old-eps))/(2*eps);model['params']['actor_action'][index]=old
        self.assertAlmostEqual(g['actor_action'][index],numerical,places=6)
        P.update(model,[([r],1,0)])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.json';P.save_model(model,path);loaded=P.load_model(path,'rules')
            self.assertEqual(P.fingerprint(model),P.fingerprint(loaded))

    def test_missing_context_fallback_and_legal_win(self):
        P=self.api();obs,actions=self.fixture();obs.pop('teacher_analysis')
        model=P.new_model('rules');p,_,_=P.distribution(model,obs,actions,0)
        self.assertEqual(int(p.argmax()),0);self.assertTrue((p>0).all())
        i,_=P.choose(model,obs,[{'type':'guo'},{'type':'hu'}],0,random.Random(1),training=True)
        self.assertEqual(i,1)


if __name__=='__main__':unittest.main()

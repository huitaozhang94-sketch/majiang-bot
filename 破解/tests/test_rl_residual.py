import copy
import json
import math
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
import rl_runtime as R
from training import policy as P
from engine.mj_engine import parse_hand


class ResidualTests(unittest.TestCase):
    def body(self):
        return {'state':{'hand':parse_hand('123456789万12578筒'),
                         'my_index':0,'melds':[],'remaining_tiles':30}}

    def model(self):
        self.assertTrue(hasattr(P,'new_residual_model'),'missing rule-preserving learned policy')
        return P.new_residual_model('test-rules')

    def test_untrained_policy_preserves_final_baseline_even_if_shanten_worse(self):
        model=self.model()
        context={'model':model,'status':{}}
        self.assertEqual(R.choose(context,self.body(),[0,13],0,
            details={'scores':{0:.1,13:.9},'risks':{0:.05,13:.8}}),0)
        self.assertTrue(context['status']['used'])

    def test_protected_route_cannot_be_overridden_and_adds_no_gradient(self):
        model=self.model();model['weights']=[100.]*len(P.FEATURES)
        context={'model':model,'status':{},'_trajectory':[],'_training_rng':random.Random(1),'_stats':{}}
        self.assertEqual(R.choose(context,self.body(),[0,13],0,details={'protect':True}),0)
        self.assertFalse(context['status'].get('used',False))
        self.assertEqual(context['_trajectory'],[])
        self.assertEqual(context['_stats']['protected'],1)

    def test_offline_sampling_records_exact_policy_gradient_probabilities(self):
        model=self.model();obs=self.body();saved=copy.deepcopy(obs)
        details={'scores':{0:.2,13:.1},'risks':{0:.1,13:.1}}
        actions=[{'type':'discard','tile':c} for c in (0,13)]
        vectors,probs=P.residual_distribution(model,obs,actions,0,details)
        seed=19;expected=random.Random(seed).choices(range(2),weights=probs)[0]
        context={'model':model,'status':{},'_training_rng':random.Random(seed),'_trajectory':[]}
        selected=R.choose(context,obs,[13,0],0,details=details)
        self.assertEqual(selected,actions[expected]['tile'])
        self.assertEqual(context['_trajectory'],[(vectors,expected,probs)])
        self.assertEqual(obs,saved)
        before=list(model['weights']);P.reinforce_update(model,context['_trajectory'],1.,.03)
        self.assertNotEqual(model['weights'],before)

    def test_hidden_fields_do_not_affect_residual_distribution(self):
        model=self.model();body=self.body();altered=copy.deepcopy(body)
        altered['state'].update(wall=[26]*50,opponent_hands=[[0]*13]*3)
        actions=[{'type':'discard','tile':c} for c in (0,13)]
        self.assertEqual(P.residual_distribution(model,body,actions,0,{}),
                         P.residual_distribution(model,altered,actions,0,{}))

    def test_equal_score_higher_risk_action_never_overrides_safer_baseline(self):
        model=self.model();model['weights'][5]=-100.
        actions=[{'type':'discard','tile':c} for c in (0,13)]
        _,probs=P.residual_distribution(model,self.body(),actions,0,
            {'scores':{0:1.,13:1.},'risks':{0:.08,13:.14}})
        self.assertEqual(probs,[1.,0.])

    def test_malformed_rule_metrics_fall_back_without_training_samples(self):
        context={'model':self.model(),'status':{},'_trajectory':[],'_training_rng':random.Random(1)}
        self.assertEqual(R.choose(context,self.body(),[0,13],13,
                                  details={'scores':{0:float('nan'),13:0}}),13)
        self.assertEqual(context['status']['state'],'fallback')
        self.assertEqual(context['_trajectory'],[])

    def test_unknown_policy_kind_rejected_by_model_validation(self):
        model=P.new_model('test-rules');model['policy_kind']='typo'
        model['fingerprint']=P.model_fingerprint(model)
        with self.assertRaises(ValueError):P.validate_model(model)

    def test_logged_flush_comparison_route_survives_extreme_model_weight(self):
        import decider as C
        path=Path(__file__).resolve().parents[1]/'diagnostics/20261113-live-0108/decisions.jsonl'
        body=next(json.loads(line)['body'] for line in path.read_text(encoding='utf8').splitlines()
                  if json.loads(line)['ts']=='2026-11-13 01:09:34')
        plain=C._decide_state(dict(body,use_rl=False))
        self.assertTrue(plain['analysis']['value_chase'])
        self.assertEqual(plain['analysis']['route'],'FLUSH')
        model=self.model();model['weights'][0]=100
        context={'model':model,'status':{},'_trajectory':[],'_stats':{}}
        result=C._decide_state(dict(body,use_rl=True),rl_context=context)
        self.assertEqual(result['tile_label'],plain['tile_label'])
        self.assertTrue(result['analysis']['value_chase'])
        self.assertEqual(context['_trajectory'],[])
        self.assertEqual(context['_stats']['protected'],1)

if __name__=='__main__':unittest.main()

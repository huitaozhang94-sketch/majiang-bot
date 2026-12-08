import math
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
import decider as C
from training import risk_calibration as R
from training.policy import new_residual_model,model_fingerprint,validate_model

class CalibratedRiskProfileTests(unittest.TestCase):
    def model(self):
        m=new_residual_model('test')
        m.update(decision_profile='calibrated_risk_v1',goal_risk_weight=.25,
            risk_classifier={'features':R.FEATURES,'weights':[-2.]+[0.]*11})
        m['fingerprint']=model_fingerprint(m)
        return m
    def body(self):
        return {'state':{'hand':[{'suit':c//9,'rank':c%9+1} for c in C.E.parse_hand('12345689万124578条')],
            'my_index':0,'dingque_suit':1,'dingque_suits':{'0':1,'1':1,'2':1,'3':1},
            'melds':[],'discards':{},'opponent_melds':{},'is_my_turn':True,'remaining_tiles':35},'available':['discard']}
    def test_declared_lack_is_exactly_safe_only_if_all_active_opponents_lack_it(self):
        self.assertTrue(hasattr(R,'table'),'missing calibrated risk table')
        state=self.body()['state'];m=self.model()['risk_classifier']
        risks=R.table(state,[0,9],m)
        self.assertEqual(risks[9],0.)
        self.assertAlmostEqual(risks[0],1/(1+math.exp(2)))
    def test_profile_exposes_simulator_probability_and_bounded_relative_score(self):
        result=C._decide_state(self.body(),rl_context={'model':self.model(),'status':{}})
        an=result['analysis']
        self.assertEqual(an.get('risk_estimator'),'public_logistic_v1')
        self.assertIn('模拟',an['risk_estimator_basis'])
        for p in an['calibrated_risk'].values():self.assertTrue(0<=p<=1)
    def test_bad_classifier_is_rejected_before_runtime(self):
        for weights in ([0.], [float('inf')]*12, ['0']*12):
            m=self.model();m['risk_classifier']['weights']=weights;m['fingerprint']=model_fingerprint(m)
            with self.subTest(weights=weights),self.assertRaises(ValueError):validate_model(m)
    def test_predict_rejects_dimension_mismatch(self):
        with self.assertRaises(ValueError):R.predict({'weights':[1.]},[1.,2.])
        with self.assertRaises(ValueError):R.predict({'weights':[1.]},[float('nan')])

    def test_unknown_wall_falls_back_without_crashing_or_claiming_calibration(self):
        body=self.body();body['state']['remaining_tiles']=None
        result=C._decide_state(body,rl_context={'model':self.model(),'status':{}})
        self.assertEqual(result['action_type'],'discard')
        self.assertEqual(result['analysis']['risk_estimator'],'fallback')

    def test_ready_value_comparison_uses_new_risk_pressure(self):
        import json
        from unittest.mock import patch
        p=Path(__file__).resolve().parents[1]/'diagnostics/20261113-live-0108/decisions.jsonl'
        body=next(json.loads(x)['body'] for x in p.read_text(encoding='utf8').splitlines() if json.loads(x)['ts'].endswith('01:10:15'))
        def probabilities(state,candidates,model):return {c:float(c==19) for c in candidates}
        with patch.object(R,'table',side_effect=probabilities):
            a=C._decide_state(body,rl_context={'model':self.model(),'status':{}})
        def reverse(state,candidates,model):return {c:float(c==22) for c in candidates}
        with patch.object(R,'table',side_effect=reverse):
            b=C._decide_state(body,rl_context={'model':self.model(),'status':{}})
        scores_a={x['tile']:x['score'] for x in a['analysis']['decision_candidates']}
        scores_b={x['tile']:x['score'] for x in b['analysis']['decision_candidates']}
        self.assertNotEqual(scores_a,scores_b)
        self.assertNotEqual(a['tile_label'],b['tile_label'])

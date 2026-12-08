import copy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
import decider as C
from training.policy import new_residual_model

class SpeedProfileTests(unittest.TestCase):
    def test_profile_metadata_rejects_unknown_modes_and_unbounded_risk_weight(self):
        from training.policy import validate_model,model_fingerprint
        for profile,weight in [('typo',.25),('win_safety_v1',-.1),('win_safety_v1',1),('win_safety_v1','0.2')]:
            m=new_residual_model('test');m.update(decision_profile=profile,goal_risk_weight=weight);m['fingerprint']=model_fingerprint(m)
            with self.subTest(profile=profile,weight=weight),self.assertRaises(ValueError):validate_model(m)

    def body(self):
        p=Path(__file__).resolve().parents[1]/'diagnostics/20261113-live-0108/decisions.jsonl'
        # This earlier real hand retains a verified flush-value advantage with
        # whole-hand middle-tile scoring; 01:09:39 no longer has that advantage.
        return next(json.loads(x)['body'] for x in p.read_text(encoding='utf8').splitlines() if json.loads(x)['ts'].endswith('01:09:34'))
    def test_opt_in_profile_uses_best_shanten_instead_of_regressing_for_flush_value(self):
        body=self.body();saved=copy.deepcopy(body)
        normal=C._decide_state(body)
        self.assertTrue(normal['analysis']['value_chase'])
        model=new_residual_model('test');model['decision_profile']='win_safety_v1'
        result=C._decide_state(body,rl_context={'model':model,'status':{}})
        self.assertEqual(result['analysis'].get('decision_profile'),'win_safety_v1')
        self.assertFalse(result['analysis']['value_chase'])
        hand=C.hand_from_state(body['state'])
        best=min(x['xiangting_after'] for x in C.E.best_discards(hand,0))
        self.assertEqual(result['analysis']['shanten'],best)
        self.assertEqual(body,saved)

    def test_corrected_middle_bonus_does_not_authorize_the_later_flush_retreat(self):
        p=Path(__file__).resolve().parents[1]/'diagnostics/20261113-live-0108/decisions.jsonl'
        body=next(json.loads(x)['body'] for x in p.read_text(encoding='utf8').splitlines()
                  if json.loads(x)['ts'].endswith('01:09:39'))
        normal=C._decide_state(body)
        self.assertEqual(normal['analysis']['shanten'],0)
        self.assertFalse(normal['analysis']['value_chase'])
        self.assertEqual(normal['analysis']['fan_potential'],2.0)

    def test_profile_risk_weight_bounded_and_does_not_override_win(self):
        from unittest.mock import patch
        body=self.body();body['state']['hand']=[{'suit':c//9,'rank':c%9+1} for c in C.E.parse_hand('123456789万12355筒')]
        body['state'].update(dingque_suit=2,is_my_turn=True)
        body['available']=['zimo','discard']
        model=new_residual_model('test');model['decision_profile']='win_safety_v1'
        with patch.object(C.RL,'choose',side_effect=AssertionError('must win')):
            self.assertEqual(C._decide_state(body,rl_context={'model':model,'status':{}})['action_type'],'zimo')

    def test_evaluation_counts_profile_changes_separately_from_zero_weight_ranker(self):
        from training.runner import live_baseline_action
        from training.policy import tile_code
        body=self.body();model=new_residual_model('test')
        model['decision_profile']='win_safety_v1';stats={}
        actions=[{'type':'discard','tile':t} for t in sorted({tile_code(x) for x in body['state']['hand']})]
        live_baseline_action(body,actions,model=model,stats=stats)
        self.assertEqual(stats.get('profile_compared'),1)
        self.assertEqual(stats.get('profile_changed'),1)

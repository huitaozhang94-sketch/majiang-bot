import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
import decider as C
from training import opening_search as O
from training.policy import new_residual_model,model_fingerprint,validate_model

class OpeningRolloutTests(unittest.TestCase):
    def test_ready_hand_can_win_after_clearing_current_fourteenth_tile(self):
        h=C.E.parse_hand('123456789万1234筒1条')
        self.assertTrue(hasattr(O,'rollout'),'missing continuation search')
        r=O.rollout(h,2,[12])
        self.assertTrue(r['won']);self.assertEqual(r['clearing_turn'],0)
        self.assertEqual(r['ready_turn'],0);self.assertEqual(r['discards'],[18])
    def test_forced_lack_draw_is_discarded_before_any_free_choice(self):
        h=C.E.parse_hand('123456万123筒1259条')
        self.assertTrue(hasattr(O,'rollout'))
        r=O.rollout(h,2,[20,1])
        self.assertTrue(all(c//9==2 for c in r['discards']))
        self.assertFalse(r['won'])
    def test_draw_order_after_prefix_does_not_change_previous_choice(self):
        h=C.E.parse_hand('123456789万1235筒')
        self.assertTrue(hasattr(O,'rollout'))
        a=O.rollout(h,2,[26,2]);b=O.rollout(h,2,[26,17])
        self.assertEqual(a['discards'][0],b['discards'][0])
        self.assertEqual(a['discards'][0],26)
        # Also cover a genuine free discard rather than only forced dingque.
        a=O.rollout(h,2,[16,2]);b=O.rollout(h,2,[16,17])
        self.assertEqual(a['discards'][0],b['discards'][0])
        self.assertNotEqual(a['discards'][0]//9,2)
    def test_profile_validation_and_real_context(self):
        m=new_residual_model('test');m.update(opening_profile='public_rollout_search_v1',opening_samples=4,opening_draws=3)
        m['fingerprint']=model_fingerprint(m);validate_model(m)
        h=C.E.parse_hand('123456万123筒1259条')
        body={'state':{'hand':[{'suit':c//9,'rank':c%9+1} for c in h]},'available':['dingque']}
        r=C._decide_state(body,rl_context={'model':m,'status':{}})
        self.assertEqual(r['dingque_search']['method'],'public_own_draw_rollout_v1')
        m['opening_draws']=0;m['fingerprint']=model_fingerprint(m)
        with self.assertRaises(ValueError):validate_model(m)

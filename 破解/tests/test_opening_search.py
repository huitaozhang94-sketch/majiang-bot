import copy
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
import decider as C
from training import opening_search as O
from training.policy import new_residual_model

class OpeningSearchTests(unittest.TestCase):
    def test_fourteen_tiles_discard_current_lack_before_hypothetical_draws(self):
        hand=C.E.parse_hand('123456789万1234筒1条')
        result=O.choose_lack(hand,{},samples=1)
        self.assertEqual(result['candidates'][2]['mean_clearing_turns'],0.)
        self.assertEqual(result['candidates'][2]['mean_after_shanten'],0.)

    def test_invalid_raw_tile_does_not_become_valid_thirteen_tile_snapshot(self):
        hand=C.E.parse_hand('123456万123筒1259条')
        body={'state':{'hand':[{'suit':c//9,'rank':c%9+1} for c in hand]+[{'suit':99,'rank':1}]},'available':['dingque']}
        m=new_residual_model('test');m['opening_profile']='public_clear_search_v1'
        self.assertEqual(C._decide_state(body,rl_context={'model':m,'status':{}})['action_type'],'wait')

    def test_invalid_opening_configuration_is_rejected(self):
        from training.policy import validate_model,model_fingerprint
        for profile,samples in [('unknown',48),('public_clear_search_v1',0),('public_clear_search_v1','48')]:
            m=new_residual_model('test');m.update(opening_profile=profile,opening_samples=samples);m['fingerprint']=model_fingerprint(m)
            with self.subTest(profile=profile,samples=samples),self.assertRaises(ValueError):validate_model(m)
    def test_absent_suit_is_chosen_with_no_clearing_cost(self):
        hand=C.E.parse_hand('123456789万1235筒')
        result=O.choose_lack(hand,{},samples=8)
        self.assertEqual(result['suit'],2)
        self.assertEqual(result['candidates'][2]['mean_clearing_turns'],0.)
    def test_hidden_fields_never_change_search_and_hand_is_immutable(self):
        hand=C.E.parse_hand('123456万123筒1259条');before=hand[:]
        a=O.choose_lack(hand,{},samples=12)
        b=O.choose_lack(hand,{'wall':[26]*50,'opponent_hands':[[0]*13]*3},samples=12)
        self.assertEqual(a,b);self.assertEqual(hand,before)
    def test_opt_in_context_routes_dingque_through_public_search(self):
        h=C.E.parse_hand('123456万123筒1259条')
        body={'state':{'hand':[{'suit':c//9,'rank':c%9+1} for c in h],'my_index':0},'available':['dingque']}
        m=new_residual_model('test');m.update(opening_profile='public_clear_search_v1',opening_samples=8)
        a=C._decide_state(body,rl_context={'model':m,'status':{}})
        self.assertIn('dingque_search',a)
        self.assertEqual(a['suit'],a['dingque_search']['suit'])

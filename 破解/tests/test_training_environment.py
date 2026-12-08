import copy
import random
import unittest
from training.environment import BloodBattleEnv
from training.rules import RulesConfig

class EnvironmentTests(unittest.TestCase):
    def test_opening_exchange_is_simultaneous_and_preserves_tiles(self):
        e = BloodBattleEnv(42)
        before = copy.deepcopy(e.hands)
        choices=[]
        for p in range(4):
            a=e.legal_actions()[0]; choices.append(a['tiles'])
            e.step(a)
            if p < 3: self.assertEqual(e.hands,before)
        for p in range(4):
            expected=before[p].copy()
            for t in choices[p]: expected.remove(t)
            expected.extend(choices[(p-e.exchange_direction)%4])
            self.assertEqual(sorted(expected),e.hands[p])
        e.assert_invariants()

    def test_illegal_action_does_not_mutate(self):
        e=BloodBattleEnv(7); before=copy.deepcopy(e.__dict__)
        with self.assertRaises(ValueError): e.step({'type':'discard','tile':0})
        self.assertEqual(e.hands,before['hands']); self.assertEqual(e.events, before['events'])

    def test_seeded_games_conserve_tiles_and_score(self):
        for seed in range(12):
            e=BloodBattleEnv(seed); rng=random.Random(seed)
            for n in range(600):
                e.assert_invariants()
                if e.terminal: break
                actions=e.legal_actions()
                wins=[a for a in actions if a['type'] in ('hu','zimo')]
                e.step(wins[0] if wins else rng.choice(actions))
            self.assertTrue(e.terminal)
            self.assertEqual(sum(e.scores),0)
            self.assertEqual(e.legal_actions(),[])

    def test_observation_is_public_and_defensive_copy(self):
        e=BloodBattleEnv(9); o=e.observe()
        self.assertNotIn('hands',o['state']); self.assertNotIn('wall',o['state'])
        o['state']['hand'].clear()
        self.assertEqual(len(e.hands[0]),13)

    def test_fingerprint_changes_with_rules(self):
        self.assertNotEqual(BloodBattleEnv(rules=RulesConfig()).rules_fingerprint,
                            BloodBattleEnv(rules=RulesConfig(call_transfer=True)).rules_fingerprint)



class BranchTests(unittest.TestCase):
    def fixture(self,hands, melds=None, discards=None):
        from collections import Counter
        e=BloodBattleEnv(1)
        e.hands=[sorted(h) for h in hands]
        e.melds=melds or [[] for _ in range(4)]
        e.meld_kinds=[['peng' if len(m)==3 else 'ming' for m in ms] for ms in e.melds]
        e.discards=discards or [[] for _ in range(4)]
        counts=Counter(t for h in e.hands+e.discards for t in h)
        counts.update(t for ms in e.melds for m in ms for t in m)
        assert all(v<=4 for v in counts.values())
        e.wall=[t for t in range(27) for _ in range(4-counts[t])]
        e.dingque=[2]*4; e.stage='discard'; e.current_player=0; e.drawn=True
        return e

    def test_forced_discard_prevents_win_and_kong(self):
        e=self.fixture([[0,0,0,0,18],[],[],[]])
        self.assertEqual(e.legal_actions(),[{'type':'discard','tile':18}])

    def test_multi_ron_takes_priority_over_peng(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,9,10]
        wait2=[0,1,2,3,4,5,6,7,8,12,12,9,11]
        e=self.fixture([[10],wait,wait2,[10,10]])
        e.step({'type':'discard','tile':10})
        self.assertEqual((e.stage,e.current_player),('hu_response',1))
        e.step({'type':'hu'})
        self.assertEqual((e.stage,e.current_player),('hu_response',2))
        e.step({'type':'hu'})
        self.assertEqual(e.winners,[1,2]); self.assertEqual(e.current_player,3)
        self.assertEqual(e.melds[3],[]); self.assertEqual(e.discards[0],[10])
        e.assert_invariants()

    def test_all_passed_wins_allow_peng_and_no_extra_draw(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,9,10]
        e=self.fixture([[10],wait,[10,10],[]])
        e.step({'type':'discard','tile':10}); e.step({'type':'guo'})
        self.assertEqual(e.current_player,2)
        wall=len(e.wall); e.step({'type':'peng','tile':10})
        self.assertEqual(len(e.wall),wall); self.assertEqual(e.melds[2],[[10]*3])
        self.assertEqual(e.discards[0],[]); e.assert_invariants()

    def test_concealed_and_exposed_kong_payments_and_replacement(self):
        e=self.fixture([[0]*4,[],[],[]]); wall=len(e.wall)
        e.step({'type':'gang','tile':0,'kind':'an'})
        self.assertEqual(e.scores,[6,-2,-2,-2]); self.assertEqual(len(e.wall),wall-1)
        e.assert_invariants()
        e=self.fixture([[0],[0]*3,[],[]]); e.step({'type':'discard','tile':0})
        e.step({'type':'gang','tile':0,'kind':'ming'})
        self.assertEqual(e.scores,[-2,2,0,0]); e.assert_invariants()

    def test_rob_added_kong_has_no_kong_payment(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,9,10]
        # Three 10s in meld and one in donor hand means waiting player cannot hold 10.
        wait=[0,1,2,3,4,5,6,7,8,9,9,11,12]
        e=self.fixture([[10],wait,[],[]],melds=[[[10]*3],[],[],[]])
        e.step({'type':'gang','tile':10,'kind':'bu'})
        self.assertEqual(e.stage,'hu_response'); e.step({'type':'hu'})
        self.assertEqual(e.winners,[1]); self.assertEqual(e.melds[0],[[10]*3])
        self.assertFalse(e.kong_payments); self.assertEqual(e.discards[0],[10])
        e.assert_invariants()

    def test_added_kong_after_pass_commits_and_draws(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,11,12]
        e=self.fixture([[10],wait,[],[]],melds=[[[10]*3],[],[],[]])
        e.step({'type':'gang','tile':10,'kind':'bu'}); e.step({'type':'guo'})
        self.assertEqual(e.scores,[3,-1,-1,-1]); self.assertEqual(e.melds[0],[[10]*4])
        self.assertEqual(e.current_player,0); e.assert_invariants()

    def test_third_winner_ends_without_drawing(self):
        h=[0,1,2,3,4,5,6,7,8,9,9,9,10,10]
        e=self.fixture([h,[],[],[]]); e.winners=[1,2]; wall=len(e.wall)
        e.step({'type':'zimo'})
        self.assertTrue(e.terminal); self.assertEqual(len(e.wall),wall)
        self.assertEqual(e.scores[1:3],[0,0]); self.assertGreater(e.scores[0],0)
        e.assert_invariants()

    def test_exhaustion_ready_nonready_pigs_and_refund(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,9,10]
        e=self.fixture([[18],wait,[0,2,4,6,8,9,11,13,15,17,0,2,4],[]])
        e.winners=[3]
        e._pay(1,2,2,'kong'); e.kong_payments=list(e.ledger)
        e._finish(True)
        reasons=[x['reason'] for x in e.ledger]
        self.assertEqual(reasons.count('huazhu'),3)
        self.assertEqual(reasons.count('dajiao'),1)
        self.assertEqual(reasons.count('tuishui'),1)
        self.assertEqual(e.ledger[-1],{'payer':2,'receiver':1,'amount':2,'reason':'tuishui'})
        e.assert_invariants()


class EdgeTests(unittest.TestCase):
    fixture = BranchTests.fixture
    def test_rob_kong_does_not_also_count_previous_kong_discard_bonus(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,11,12]
        e=self.fixture([[10],wait,[],[]],melds=[[[10]*3],[],[],[]])
        e.last_kong={'player':0,'payments':[]}
        expected=e._value(1,10,context={'qiang_gang':True})
        e.step({'type':'gang','tile':10,'kind':'bu'}); e.step({'type':'hu'})
        self.assertEqual(e.scores[1],expected)

    def test_call_transfer_and_disabled_end_settlement(self):
        wait=[0,1,2,3,4,5,6,7,8,9,9,9,10]
        e=self.fixture([[10],wait,[],[]])
        e.rules=RulesConfig(call_transfer=True)
        e._pay(2,0,2,'kong')
        e.last_kong={'player':0,'payments':list(e.ledger)}
        e.step({'type':'discard','tile':10}); e.step({'type':'hu'})
        transfers=[x for x in e.ledger if x['reason']=='call_transfer']
        self.assertEqual(transfers,[{'payer':0,'receiver':1,'amount':2,'reason':'call_transfer'}])
        e.assert_invariants()
        e=BloodBattleEnv(1,rules=RulesConfig(cha_huazhu=False,cha_dajiao=False,tuishui=False))
        e._finish(True)
        self.assertEqual(e.scores,[0]*4)

    def test_zero_wall_disables_kongs_and_terminal_step_is_immutable(self):
        e=self.fixture([[0]*4,[],[],[]]); e.wall=[]
        self.assertFalse(any(a['type']=='gang' for a in e.legal_actions()))
        e._finish(True); before=copy.deepcopy(e.events)
        with self.assertRaises(ValueError): e.step({'type':'guo'})
        self.assertEqual(e.events,before)


class ScoringAdapterTests(unittest.TestCase):
    fixture = BranchTests.fixture
    def test_confirmed_add_fan_self_draw_pays_sixteen_only_from_active_seats(self):
        e=self.fixture([[4,5,6,10,10,10,12,12,12,15,15],[],[],[]],melds=[[[14]*4],[],[],[]])
        e.meld_kinds=[['an'],[],[],[]]
        e.winners=[1,3]
        e.step({'type':'zimo'})
        self.assertEqual(e.scores,[16,0,-16,0])
        self.assertEqual(e.ledger,[{'payer':2,'receiver':0,'amount':16,'reason':'zimo'}])
        e.assert_invariants()

    def test_add_base_and_add_fan_have_distinct_rewards_and_fingerprints(self):
        e=self.fixture([[4,5,6,10,10,10,12,12,12,15,15],[],[],[]],melds=[[[14]*4],[],[],[]])
        e.meld_kinds=[['an'],[],[],[]]
        self.assertEqual(e._value(0,zimo=True),16)
        self.assertEqual(e._value(0,zimo=False),8)
        fan_fingerprint=e.rules.fingerprint()
        e.rules=RulesConfig(zimo_mode='add_base')
        self.assertEqual(e._value(0,zimo=True),9)
        self.assertNotEqual(fan_fingerprint,e.rules.fingerprint())

    def test_experimental_cap_applies_after_add_fan(self):
        e=self.fixture([[4,5,6,10,10,10,12,12,12,15,15],[],[],[]],melds=[[[14]*4],[],[],[]])
        e.meld_kinds=[['an'],[],[],[]]
        e.rules=RulesConfig(max_multiplier=8)
        self.assertEqual(e._value(0,zimo=True),8)
        with self.assertRaises(ValueError):RulesConfig(zimo_mode='unknown')

    def test_concealed_kong_keeps_menqing_and_all_simples_is_zhongzhang(self):
        e=self.fixture([[4,5,6,10,10,10,12,12,12,15,15],[],[],[]],melds=[[[14]*4],[],[],[]])
        e.meld_kinds=[['an'],[],[],[]]
        result=e.score_hand(0)
        self.assertEqual(result['fan'],8)
        self.assertIn('门清',result['types']); self.assertIn('中张',result['types']); self.assertIn('根',result['types'])

    def test_terminal_tile_removes_zhongzhang_even_with_middle_pair(self):
        e=self.fixture([[0,1,2,3,4,5,9,10,11,12,13,14,4,4],[],[],[]])
        result=e.score_hand(0)
        self.assertNotIn('中张',result['types'])
        self.assertEqual(result['fan'],2)

    def test_exposed_kong_disables_menqing_and_bonuses_are_configurable(self):
        e=self.fixture([[4,5,6,10,10,10,12,12,12,15,15],[],[],[]],melds=[[[14]*4],[],[],[]])
        e.meld_kinds=[['ming'],[],[],[]]
        self.assertNotIn('门清',e.score_hand(0)['types'])
        e.rules=RulesConfig(menqing_bonus=False,zhongzhang_bonus=False)
        self.assertEqual(e.score_hand(0)['fan'],2)



class PublicAdapterTests(unittest.TestCase):
    def test_public_meld_kinds_and_pending_source_are_defensive(self):
        e=BloodBattleEnv(0)
        e.meld_kinds[1]=['an']
        e.pending={'source':2,'tile':5,'kind':'discard'}
        o=e.observe(1)['state']
        self.assertEqual(o['meld_kinds'],['an'])
        self.assertEqual(o['opponent_meld_kinds'],[[],['an'],[],[]])
        self.assertEqual(o['pending_source'],2)
        o['opponent_meld_kinds'][1].clear()
        self.assertEqual(e.meld_kinds[1],['an'])

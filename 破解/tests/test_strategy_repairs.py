import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import mj_engine as E
import decision_value as V

RECORDS = [json.loads(x) for x in (ROOT / 'diagnostics/20261113_qidui_review/decide_20261113.jsonl').read_text(encoding='utf8').splitlines()]

def tile(c):
    return {'suit': c // 9, 'rank': c % 9 + 1}

def state(text, **kw):
    return {'hand': [tile(c) for c in E.parse_hand(text)], 'my_index': 0,
            'dingque_suit': 2, 'remaining_tiles': 30, 'river': [], 'melds': [], **kw}


class StrategyRepairs(unittest.TestCase):
    def test_real_seven_pairs_plan_is_executed(self):
        for n in (76, 79):
            b = copy.deepcopy(RECORDS[n - 1]['body'])
            with self.subTest(row=n):
                r = C.decide_state(b)
                # Real waiting values supersede the old structure bonus:
                # 1wan preserves seven pairs with a better common-window
                # score and less exposure than the old 6tong recommendation.
                self.assertEqual(r['tile_label'], 'Tile(wan,1)')
                self.assertEqual(r['analysis']['route'], 'QIDUI')
                self.assertIn('七对', r['analysis']['fan_potential_name'])
                choices = {o['tile']: o for o in r['analysis']['decision_candidates']}
                self.assertGreater(choices['Tile(wan,1)']['score'], choices['Tile(tong,6)']['score'])
                self.assertLess(choices['Tile(wan,1)']['relative_risk'], choices['Tile(tong,6)']['relative_risk'])

    def test_real_dragon_seven_pair_potential_is_not_konged_away(self):
        r = C.decide_state(copy.deepcopy(RECORDS[129]['body']))
        self.assertEqual(r['action_type'], 'guo')
        self.assertIn('七对', r['reason'])

    def test_safe_concealed_kong_still_allowed(self):
        s = state('1234569999万1235筒')
        self.assertTrue(C._gang_value_ok(C.hand_from_state(s), 0, 8, 'an', s)[0])

    def test_dead_wait_concealed_kong_rejected(self):
        s = state('1234569999万1235筒', river=[tile(13)] * 3)
        self.assertFalse(C._gang_value_ok(C.hand_from_state(s), 0, 8, 'an', s)[0])

    def test_zero_wall_rejects_kong(self):
        s = state('1234569999万1235筒', remaining_tiles=0)
        self.assertFalse(C._gang_value_ok(C.hand_from_state(s), 0, 8, 'an', s)[0])

    def test_late_not_ready_kong_rejected(self):
        s = state('1112589万234567筒', remaining_tiles=1, is_my_turn=False)
        self.assertFalse(C._gang_value_ok(C.hand_from_state(s), 0, 0, 'ming', s)[0])

    def test_supplementary_kong_threat_is_not_bypassed_by_tenpai(self):
        s = state('1234569万1235筒', melds=[{'type': 'peng', 'tiles': [tile(8)] * 3}], is_my_turn=True)
        h = C.hand_from_state(s)
        with patch('defense.threat_level', return_value=.9), \
             patch('defense.danger_table', return_value={8: .9}):
            self.assertFalse(C._gang_value_ok(h, 1, 8, 'bu', s)[0])

    def test_full_meld_tiles_are_used_in_fan_scoring(self):
        hand = E.parse_hand('12345678955万')
        f = E.calc_fan(hand, 1, open_melds=[E.parse_hand('111筒')])
        self.assertNotIn('清一色', f['types'])
        self.assertNotIn('清对', f['types'])

    def test_same_suit_meld_retains_flush_value(self):
        hand = E.parse_hand('12345678955万')
        f = E.calc_fan(hand, 1, open_melds=[E.parse_hand('111万')])
        self.assertIn('清一色', f['types'])

    def test_three_suit_kong_is_not_a_safe_positive_case(self):
        s = state('123456万7895筒1条', dingque_suit=None,
                  melds=[{'type': 'peng', 'tiles': [tile(18)] * 3}])
        self.assertFalse(C._gang_value_ok(C.hand_from_state(s), 1, 18, 'bu', s)[0])

    def test_kong_comparison_does_not_mutate_state(self):
        s = state('123456999万1235筒', river=[tile(8)], is_my_turn=False)
        saved = copy.deepcopy(s)
        h = C.hand_from_state(s)
        self.assertTrue(C._gang_value_ok(h, 0, 8, 'ming', s)[0])
        self.assertEqual(s, saved)
        after, mk, projected = V.kong_state(h, 0, 8, 'ming', s)
        self.assertEqual(len(after) + 3 * mk, 13)
        self.assertEqual(V.inventory(after, projected)[8], 4)

    def test_kong_does_not_needlessly_halve_live_waits(self):
        s = state('11112345678899万')
        self.assertFalse(C._gang_value_ok(C.hand_from_state(s), 0, 0, 'an', s)[0])

    def test_drawing_fourth_visible_copy_never_appears_in_lookahead(self):
        s = state('123456789万1235筒')
        hand = C.hand_from_state(s)
        vis = {c: 4 for c in range(27)}
        self.assertEqual(V.draw_lookahead(hand, 0, s, vis), 0)

    def test_lookahead_deadline_has_legal_fallback_signal(self):
        s = state('123456789万1235筒')
        self.assertIsNone(V.draw_lookahead(C.hand_from_state(s), 0, s, {}, deadline=0))

    def test_lookahead_keeps_nonwinning_draw_probability_mass(self):
        s = state('123456789万1235筒')
        hand = C.hand_from_state(s)
        vis = V.inventory(hand, s)
        pool = sum(4 - vis.get(c, 0) for c in range(27))
        self.assertAlmostEqual(V.draw_lookahead(hand, 0, s, vis), 3 / pool)

    def test_last_lookahead_operation_over_budget_is_discarded(self):
        s = state('123456789万1235筒')
        hand = C.hand_from_state(s)
        vis = {c: 4 for c in range(27)}; vis[13] = 1
        now = [0.0]
        original = E.is_hu
        def slow_hu(*args, **kwargs):
            now[0] = 2.0
            return original(*args, **kwargs)
        with patch.object(V, 'monotonic', side_effect=lambda: now[0]), \
             patch.object(E, 'is_hu', side_effect=slow_hu):
            self.assertIsNone(V.draw_lookahead(hand, 0, s, vis, deadline=1.0))

    def test_last_candidate_over_budget_discards_all_previews(self):
        source = ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl'
        body = json.loads(source.read_text(encoding='utf8').splitlines()[12])['body']
        now = [0.0]
        def expired_preview(*args, **kwargs):
            now[0] = 1.0
            return {'complete': True, 'candidates': {}}
        with patch.object(C, 'monotonic', side_effect=lambda: now[0]), \
             patch.object(C.CS, 'evaluate_discards', side_effect=expired_preview):
            result = C.decide_state(body)
        self.assertFalse(result['analysis']['lookahead_used'])

    def test_late_five_pairs_can_pung_into_live_ready_hand(self):
        for remain, expected in ((1, 'peng'), (30, 'guo')):
            with self.subTest(remaining=remain):
                s = state('111223344万2259筒', remaining_tiles=remain,
                          pending_tile=tile(10), river=[tile(10)], is_my_turn=False)
                result = C.decide_state({'state': s, 'available': ['peng', 'pass']})
                self.assertEqual(result['action_type'], expected)
                if expected == 'peng':
                    self.assertIn('向听1→0', result['reason'])

    def test_seven_pairs_plan_does_not_pung_away_its_closed_hand(self):
        hand = E.parse_hand('11223344万33557筒')
        s = state('11223344万33557筒', is_my_turn=False, pending_tile=tile(0))
        result = C.decide_state({'state': s, 'available': ['peng', 'pass']})
        self.assertEqual(result['action_type'], 'guo')
        self.assertIn('七对', result['reason'])

    def test_only_late_high_threat_allows_safer_one_step_retreat(self):
        source = ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl'
        body = json.loads(source.read_text(encoding='utf8').splitlines()[12])['body']
        def risk(st, mi, candidates):
            return {c: .0 if c == 8 else .95 for c in candidates}
        with patch('defense.threat_level', return_value=.95), \
             patch('defense.danger_table', side_effect=risk), \
             patch('infer.infer_all', return_value={}), \
             patch('infer.deal_in_risk', side_effect=risk):
            late = copy.deepcopy(body); late['state']['remaining_tiles'] = 8
            answer = C.decide_state(late)
            self.assertEqual(answer['tile_label'], 'Tile(wan,9)')
            self.assertTrue(answer['analysis']['defensive_escape'])
            early = copy.deepcopy(body); early['state']['remaining_tiles'] = 40
            answer = C.decide_state(early)
            self.assertFalse(answer['analysis']['defensive_escape'])
            self.assertEqual(answer['analysis']['shanten'], 1)


if __name__ == '__main__':
    unittest.main()

"""Regression cases captured in the real 00:06–00:08 round, never sent to game."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import mj_engine as E

RECORDS = [json.loads(line) for line in
           (ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl').read_text(encoding='utf-8').splitlines()]


def case(n):
    return copy.deepcopy(RECORDS[n - 1]['body'])


class LatestRound(unittest.TestCase):
    def test_real_mislabelled_hu_is_not_passed(self):
        response = C.decide_state(case(49))
        self.assertEqual(response['action_type'], 'hu')
        self.assertEqual(response['tile_label'], 'Tile(tong,9)')

    def test_tang_opponent_offer_already_in_hand_still_wins(self):
        b = case(49)
        b['state']['pending_tile'] = {'suit': 1, 'rank': 9}
        b['state']['hand'].append({'suit': 1, 'rank': 9})
        result = C.decide_state(b)
        self.assertEqual(result['action_type'], 'hu')

    def test_historical_same_tile_does_not_hide_current_offer_from_inventory(self):
        codes = [0, 1, 2, 8, 9, 10, 11, 12, 13, 13, 14, 15, 15]
        tile = lambda c: {'suit': c // 9, 'rank': c % 9 + 1}
        b = {'state': {'hand': [tile(c) for c in codes], 'dingque_suit': 2,
                       'is_my_turn': False, 'pending_tile': tile(13),
                       'river': [tile(13)]}, 'available': ['peng', 'pass']}
        self.assertNotEqual(C.decide_state(b)['action_type'], 'peng')

    def test_tang_is_not_unconditionally_treated_as_hu(self):
        b = case(49)
        b['state']['hand'][0] = {'suit': 0, 'rank': 6}
        self.assertNotIn(C.decide_state(b)['action_type'], ('hu', 'zimo'))

    def test_tang_self_draw_still_works(self):
        self.assertEqual(C.decide_state(case(59))['action_type'], 'zimo')

    def test_13_tile_requests_during_dingque_do_not_click(self):
        for n in (5, 6):
            with self.subTest(row=n):
                self.assertEqual(C.decide_state(case(n))['action_type'], 'wait')

    def test_off_turn_14_tiles_do_not_authorize_discard(self):
        b = case(13)
        b['state']['is_my_turn'] = False
        self.assertEqual(C.decide_state(b)['action_type'], 'wait')

    def test_same_shanten_candidates_prevent_unvalidated_regression(self):
        for n in (13, 18):
            b = case(n); hand = C.hand_from_state(b['state'])
            result = C.decide_state(b)
            picked = next(c for c in hand if C.label_of(c) == result['tile_label'])
            after = hand.copy(); after.remove(picked)
            with self.subTest(row=n):
                self.assertEqual(E.xiangting(after), 1)

    def test_peng_offer_recovered_from_consistent_opponent_river(self):
        for n in (10, 24):
            b = case(n); before = copy.deepcopy(b)
            with self.subTest(row=n):
                self.assertEqual(C.decide_state(b)['action_type'], 'peng')
                self.assertEqual(b, before, 'Do not mutate the incoming snapshot')

    def test_peng_dead_wait_is_rejected_even_with_explicit_tile(self):
        b = case(34); b['state']['pending_tile'] = {'suit': 1, 'rank': 5}
        result = C.decide_state(b)
        self.assertNotEqual(result['action_type'], 'peng')
        self.assertIn('活', result.get('reason', ''))

    def test_ambiguous_offer_waits_without_clicking_pass(self):
        b = case(49)
        b['state']['discards']['3'].append({'suit': 1, 'rank': 9})
        self.assertEqual(C.decide_state(b)['action_type'], 'wait')

    def test_own_discard_cannot_be_recovered_as_opponent_offer(self):
        b = case(49)
        b['state']['discards']['1'].append({'suit': 1, 'rank': 9})
        self.assertEqual(C.decide_state(b)['action_type'], 'wait')

    def test_game_over_does_not_click(self):
        b = case(49); b['state']['game_over'] = True
        self.assertEqual(C.decide_state(b)['action_type'], 'wait')

    def test_no_action_menu_does_not_click_pass(self):
        self.assertEqual(C.decide_state({'state': {}, 'available': []})['action_type'], 'wait')


if __name__ == '__main__':
    unittest.main()

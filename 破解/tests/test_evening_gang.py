import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import decision_value as V


def logged_request():
    path = ROOT / 'diagnostics/20261113-evening-review/source_snapshots/decide_20261113.jsonl'
    with path.open(encoding='utf8') as stream:
        for line in stream:
            row = json.loads(line)
            if row.get('ts') == '2026-11-13 18:55:09':
                return row['body']
    raise AssertionError('Missing immutable 18:55:09 kong replay')


class EveningGangTests(unittest.TestCase):
    def test_logged_kong_loses_twenty_live_outs_without_progress(self):
        body = logged_request()
        state = body['state']
        hand = C.hand_from_state(state)
        before = V.best_summary(hand, 0, state)
        after, count, future = V.kong_state(hand, 0, 10, 'ming', state)
        post = V.summary(after, count, future)
        self.assertEqual((before['shanten'], post['shanten']), (2, 2))
        self.assertEqual((before['ukeire'], post['ukeire']), (33, 13))
        self.assertFalse(C._gang_value_ok(hand, 0, 10, 'ming', state)[0])

    def test_logged_request_no_longer_selects_damaging_kong(self):
        self.assertNotEqual(C.decide_state(logged_request())['action_type'], 'gang')

    def test_replacement_draw_can_compensate_small_outs_loss(self):
        hand = [0, 0, 0, 0, 1, 2, 3, 7, 9, 9, 14, 15, 16, 17]
        state = {'hand': [V.tile(c) for c in hand], 'my_index': 0,
                 'dingque_suit': 2, 'melds': [], 'remaining_tiles': 48,
                 'river': [], 'discards': {}, 'opponent_melds': {}, 'is_my_turn': True}
        before = V.best_summary(hand, 0, state)
        after, count, future = V.kong_state(hand, 0, 0, 'an', state)
        post = V.summary(after, count, future)
        self.assertEqual((before['shanten'], post['shanten']), (1, 1))
        self.assertEqual((before['ukeire'], post['ukeire']), (39, 37))
        self.assertTrue(C._gang_value_ok(hand, 0, 0, 'an', state)[0])

    def test_hidden_tiles_do_not_change_kong_comparison_or_mutate_request(self):
        state = logged_request()['state']
        hand = C.hand_from_state(state)
        expected = C._gang_value_ok(hand, 0, 10, 'ming', state)
        altered = copy.deepcopy(state)
        altered['wall'] = [0] * 56
        altered['opponent_hands'] = {'0': [V.tile(10)] * 13}
        original = copy.deepcopy(altered)
        self.assertEqual(C._gang_value_ok(hand, 0, 10, 'ming', altered), expected)
        self.assertEqual(altered, original)

    def test_marginal_supplementary_kong_accounts_for_robbery_risk(self):
        hand = [0, 1, 2, 3, 4, 9, 10, 15, 16, 17, 17]
        state = {'hand': [V.tile(c) for c in hand], 'my_index': 0,
                 'dingque_suit': 2, 'melds': [{'type': 'peng', 'tiles': [V.tile(0)] * 3}],
                 'remaining_tiles': 48, 'river': [], 'discards': {},
                 'opponent_melds': {}, 'is_my_turn': True}
        # Both cases are below the old hard veto (.6 threat / .55 risk).
        # The bounded kong credit offsets a small deficit only in the quiet case.
        with patch('defense.threat_level', return_value=.1), \
                patch('defense.danger_table', return_value={0: .1}):
            self.assertTrue(C._gang_value_ok(hand, 1, 0, 'bu', state)[0])
        with patch('defense.threat_level', return_value=.5), \
                patch('defense.danger_table', return_value={0: .5}):
            self.assertFalse(C._gang_value_ok(hand, 1, 0, 'bu', state)[0])

    def test_legal_win_still_precedes_kong(self):
        hand = C.E.parse_hand('123456999万1235筒')
        state = {'hand': [V.tile(c) for c in hand], 'my_index': 0,
                 'dingque_suit': 2, 'melds': [], 'remaining_tiles': 48,
                 'river': [V.tile(13)], 'is_my_turn': False}
        result = C.decide_response(hand, 0, ['hu', 'gang'], state, ptile=13)
        self.assertEqual(result['action_type'], 'hu')


if __name__ == '__main__':
    unittest.main()

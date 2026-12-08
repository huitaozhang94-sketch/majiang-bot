"""Real response regressions: clearing a lack suit does not itself forbid pung."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C


def cases():
    return json.loads((ROOT / 'tests/fixtures/peng_while_clearing.json').read_text(encoding='utf8'))


class PengWhileClearing(unittest.TestCase):
    def test_real_beneficial_calls_are_compared_even_with_three_or_four_lack_tiles(self):
        for row in cases():
            body = copy.deepcopy(row['body']); saved = copy.deepcopy(body)
            with self.subTest(ts=row['ts']):
                result = C.decide_state(body)
                self.assertEqual(result['action_type'], 'peng')
                comparison = result['analysis']['call_comparison']
                self.assertEqual(comparison['lack_after_discard'], comparison['lack_before'] - 1)
                self.assertLessEqual(comparison['projected_shanten_after'], comparison['projected_shanten_before'])
                self.assertIn('清缺', result['analysis']['explanation'])
                self.assertEqual(body, saved)

    def test_claimed_tile_in_fourteen_tile_snapshot_has_same_decision(self):
        body = cases()[1]['body']; s = body['state']
        hand = C.hand_from_state(s)
        offered, _ = C._offered_tile(s, set(body['available']), hand, 0)
        # An appended opponent tile is only identifiable with explicit offer
        # evidence; a 14-tile river-only snapshot must continue to wait.
        body = copy.deepcopy(body)
        body['state']['pending_tile'] = C.V.tile(offered)
        expected = C.decide_state(body)
        body = copy.deepcopy(body)
        body['state']['hand'].append(C.V.tile(offered))
        result = C.decide_state(body)
        self.assertEqual(result['action_type'], 'peng')
        self.assertEqual(result['tile_label'], expected['tile_label'])
        self.assertEqual(result['analysis']['call_comparison'], expected['analysis']['call_comparison'])

    def test_pending_lack_suit_cannot_be_punged(self):
        hand = C.E.parse_hand('123456万115筒7788条')
        state = {'hand': [C.V.tile(c) for c in hand], 'dingque_suit': 1,
                 'is_my_turn': False, 'pending_tile': C.V.tile(9), 'my_index': 0}
        result = C.decide_state({'state': state, 'available': ['peng', 'pass']})
        self.assertEqual(result['action_type'], 'guo')
        self.assertIn('缺门', result['reason'])

    def test_ready_call_preference_does_not_need_a_zero_lack_gate_to_allow_regular_call(self):
        body = cases()[1]['body']; s = body['state']; h = C.hand_from_state(s)
        offered, source = C._offered_tile(s, set(body['available']), h, 0)
        for prefer in (False, True):
            with self.subTest(prefer=prefer):
                result = C._try_peng(h, 0, body['available'], offered, s, source, prefer_ready=prefer)
                self.assertEqual(result['action_type'], 'peng')

    def test_incomplete_offer_keeps_waiting(self):
        row = cases()[0]; body = copy.deepcopy(row['body'])
        body['state']['river'] = []; body['state']['discards'] = {}
        body['state'].pop('pending_tile', None); body['state'].pop('last_tile', None)
        self.assertEqual(C.decide_state(body)['action_type'], 'wait')

    def test_same_projected_distance_does_not_sacrifice_improving_draws(self):
        hand = C.E.parse_hand('122334456万1筒234条')
        state = {'hand': [C.V.tile(c) for c in hand], 'dingque_suit': 2,
                 'is_my_turn': False, 'pending_tile': C.V.tile(2),
                 'my_index': 0, 'remaining_tiles': 40, 'melds': []}
        result = C.decide_state({'state': state, 'available': ['peng', 'pass']})
        self.assertEqual(result['action_type'], 'guo')
        self.assertIn('进张', result['reason'])

    def test_late_unchanged_progress_still_passes(self):
        body = copy.deepcopy(cases()[2]['body'])
        body['state']['remaining_tiles'] = 8
        result = C.decide_state(body)
        self.assertEqual(result['action_type'], 'guo')

    def test_pung_explanation_labels_the_future_discard_as_an_example(self):
        body = cases()[1]['body']; s = body['state']
        answer = C.decide_state(body)
        h = C.hand_from_state(s)
        offered, _ = C._offered_tile(s, set(body['available']), h, 0)
        after, future = C.V.pung_state(h, offered, s)
        future['is_my_turn'] = True
        actual = C.decide_discard(after, 1, future, ['discard'])
        comparison = answer['analysis']['call_comparison']
        self.assertNotEqual(actual['tile_label'], comparison['planned_discard'])
        self.assertIn('可先打', answer['analysis']['explanation'])
        self.assertTrue(comparison['discard_is_example'])


if __name__ == '__main__':
    unittest.main()

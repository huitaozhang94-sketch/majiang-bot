"""Fixed four-seat blood-battle presence; optional isolated target for staging."""
import importlib.util
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
target = Path(os.environ.get('PUBLIC_PRESENCE_TARGET', ROOT / 'srv/defense.py'))
spec = importlib.util.spec_from_file_location('presence_target', target)
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
infer_target = Path(os.environ.get('PUBLIC_INFER_TARGET', ROOT / 'srv/infer.py'))
infer_spec = importlib.util.spec_from_file_location('presence_infer_target', infer_target)
I = importlib.util.module_from_spec(infer_spec)
infer_spec.loader.exec_module(I)


class PublicPresenceTests(unittest.TestCase):
    def test_real_r5_partial_presence_does_not_remove_unwon_seats(self):
        # Public request 1045, 18:55:12: P2, present=[2,3], nobody has won.
        self.assertEqual(D.alive_opponents({'present_seats': [2, 3], 'won_players': []}, 2), [0, 1, 3])

    def test_real_r17_partial_presence_does_not_remove_unwon_seats(self):
        self.assertEqual(D.alive_opponents({'present_seats': [0, 3], 'won_players': []}, 0), [1, 2, 3])

    def test_partial_presence_keeps_base_risk_for_missing_opponents(self):
        state = {'present_seats': [0, 3], 'won_players': [], 'dingque_suits': {'3': 2}}
        _, detail = D.danger_table(state, 0, [18], per_seat=True)
        self.assertEqual(set(detail[18]), {1, 2, 3})
        self.assertEqual(detail[18][3], 0)
        self.assertGreater(detail[18][1], 0)
        self.assertGreater(detail[18][2], 0)

    def test_known_winners_are_not_revived_by_presence(self):
        state = {'present_seats': [0, 1, 2, 3], 'won_players': [1, {'seat': 2}]}
        self.assertEqual(D.alive_opponents(state, 0), [3])

    def test_dictionary_index_and_duplicate_winners(self):
        state = {'present_seats': [0], 'won_players': [{'index': 1}, {'seat': 2}, 2]}
        self.assertEqual(D.alive_opponents(state, 0), [3])

    def test_only_valid_integer_seats_mark_winners(self):
        state = {'won_players': [False, True, -1, 4, '2', None, {}, {'seat': 7}, {'index': '3'}]}
        self.assertEqual(D.alive_opponents(state, 0), [1, 2, 3])

    def test_empty_unknown_and_malformed_presence_cannot_change_membership(self):
        for present in (None, [], {}, [9], [0, 1, 2, 3], 'unknown'):
            with self.subTest(present=present):
                self.assertEqual(D.alive_opponents({'present_seats': present}, 1), [0, 2, 3])

    def test_game_over_has_no_active_opponents(self):
        self.assertEqual(D.alive_opponents({'game_over': True, 'present_seats': [0, 1, 2, 3]}, 0), [])
        self.assertEqual(D.alive_opponents({'game_over': False}, 0), [1, 2, 3])

    def test_all_other_players_won_means_empty(self):
        self.assertEqual(D.alive_opponents({'won_players': [0, 1, 3]}, 2), [])

    def test_unknown_own_seat_cannot_hide_an_opponent(self):
        for me in (-1, None, True):
            self.assertEqual(D.alive_opponents({'present_seats': [3]}, me), [0, 1, 2, 3])


class PublicInferencePresenceTests(unittest.TestCase):
    def setUp(self):
        self.binding = patch.dict(sys.modules, {'defense': D})
        self.binding.start()
        self.addCleanup(self.binding.stop)

    def actual_r5(self):
        path = ROOT / 'diagnostics/20261113-evening-review/source_snapshots/decide_20261113.jsonl'
        with path.open(encoding='utf8') as stream:
            for n, line in enumerate(stream, 1):
                if n == 1045:
                    row = json.loads(line)
                    self.assertEqual(row['ts'], '2026-11-13 18:55:12')
                    return row['body']['state']
        self.fail('missing frozen real request')

    def test_real_r5_infers_every_unwon_opponent_and_preserves_input(self):
        state = self.actual_r5(); before = copy.deepcopy(state)
        self.assertEqual(set(I.infer_all(state, 2)), {0, 1, 3})
        self.assertEqual(state, before)

    def test_real_r5_risk_is_invariant_to_partial_presence(self):
        state = self.actual_r5()
        full = copy.deepcopy(state); full['present_seats'] = [0, 1, 2, 3]
        expected = I.deal_in_risk(full, 2)
        self.assertGreater(max(expected.values()), 0)
        self.assertEqual(I.deal_in_risk(state, 2), expected)

    def test_real_r5_ui_summary_contains_previously_omitted_profiles(self):
        summary = I.threat_summary(self.actual_r5(), 2)
        self.assertEqual(set(summary['profiles']), {0, 1, 3})
        self.assertEqual(summary['n_alive_can_hu'], 3)

    def test_infer_risk_and_ui_do_not_revive_explicit_winners(self):
        state = {'my_index': 0, 'present_seats': [0],
                 'won_players': [{'seat': 1}, {'index': 2}], 'dingque_suits': {'3': 2}}
        self.assertEqual(set(I.infer_all(state)), {3})
        self.assertEqual(set(I.threat_summary(state, 0)['profiles']), {3})
        self.assertEqual(I.deal_in_risk(state, 0, [18]), {18: 0})

    def test_game_over_clears_inference_risk_and_ui(self):
        state = {'game_over': True, 'my_index': 0}
        self.assertEqual(I.infer_all(state), {})
        self.assertEqual(I.deal_in_risk(state, 0, [0, 10]), {0: 0, 10: 0})
        self.assertEqual(I.threat_summary(state, 0)['profiles'], {})

    def test_infer_uses_same_strict_winner_validation_as_defense(self):
        state = {'my_index': 0, 'present_seats': [0, 3],
                 'won_players': [True, '2', -1, 9, {'seat': False}]}
        self.assertEqual(set(I.infer_all(state)), set(D.alive_opponents(state, 0)))
        self.assertEqual(set(I.infer_all(state)), {1, 2, 3})


if __name__ == '__main__':
    unittest.main()

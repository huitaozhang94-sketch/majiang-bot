import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import strategy_value as S
import decider as C


class DrawHorizon(unittest.TestCase):
    def test_current_discard_needs_a_full_rotation_before_next_draw(self):
        for remain, expected in ((0, 0), (1, 0), (3, 0), (4, 1), (7, 1), (16, 4)):
            with self.subTest(remaining=remain):
                self.assertEqual(S.own_draw_horizon({'my_index': 0, 'remaining_tiles': remain}), expected)

    def test_finished_players_are_removed_from_rotation(self):
        state = {'my_index': 0, 'remaining_tiles': 3, 'won_players': [1, 3]}
        self.assertEqual(S.own_draw_horizon(state), 1)
        self.assertEqual(S.own_draw_horizon(dict(state, remaining_tiles=8)), 4)

    def test_won_or_finished_game_has_no_future_draws(self):
        for state in ({'my_index': 0, 'won_players': [0]}, {'game_over': True},
                      {'my_index': 0, 'won_players': [1, 2, 3]}):
            self.assertEqual(S.own_draw_horizon(state), 0)

    def test_unknown_wall_uses_explicit_capped_assumption(self):
        self.assertEqual(S.own_draw_horizon({'my_index': 0}), 4)
        self.assertEqual(S.own_draw_horizon({'my_index': 0, 'remaining_tiles': -1}), 0)
        self.assertEqual(S.own_draw_horizon({'my_index': 0, 'remaining_tiles': 20}, cap=2), 2)

    def test_ready_value_does_not_invent_last_wall_draw(self):
        rows = [json.loads(x) for x in (ROOT / 'diagnostics/20261113-live-0108/decisions.jsonl').read_text(encoding='utf8').splitlines()]
        body = copy.deepcopy(next(r['body'] for r in rows if r['ts'].endswith('01:10:15')))
        body['state']['remaining_tiles'] = 0
        result = C.decide_state(body)
        self.assertEqual(result['analysis']['value_model']['own_draw_window'], 0)
        self.assertTrue(all(c['window_attack'] == 0 for c in result['analysis']['decision_candidates']))


if __name__ == '__main__':
    unittest.main()

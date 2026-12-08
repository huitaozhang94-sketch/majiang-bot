"""Current win value and chasing costs must be explicit, without invented EV."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C


def case(at):
    rows = json.loads((ROOT/'tests/fixtures/flush_2233.json').read_text(encoding='utf8'))
    return next(r['body'] for r in rows if r['ts'].endswith(at))


class HuValueExplanation(unittest.TestCase):
    def test_current_small_win_reports_value_and_three_side_tiles(self):
        reply = C.decide_state(case('22:33:39'))
        value = reply['analysis']['hu_value']
        self.assertEqual(value['base_fan'], 2)
        self.assertEqual(value['win_kind'], 'discard_win')
        self.assertEqual(value['flush_route']['side_tiles'], 3)
        self.assertIsNone(value['pass_expected_value'])
        self.assertIn('基础2倍', reply['analysis']['explanation'])
        self.assertEqual(reply['action_type'], 'hu')

    def test_concealed_kong_win_reports_actual_menqing_base_value(self):
        reply = C.decide_state(case('22:34:10'))
        value = reply['analysis']['hu_value']
        self.assertEqual(value['base_fan'], 4)
        self.assertIn('门清', value['fan_name'])
        self.assertIn('过胡', reply['analysis']['explanation'])
        self.assertNotIn('可胡必胡', reply['analysis']['explanation'])

    def test_self_draw_is_identified_even_when_client_uses_hu_action(self):
        reply = C.decide_state(case('22:35:19'))
        value = reply['analysis']['hu_value']
        self.assertEqual(value['win_kind'], 'self_draw')
        self.assertEqual(value['active_opponents'], [0, 3])
        self.assertEqual(value['flush_route']['status'], 'blocked_by_mixed_melds')
        self.assertIn('自摸', reply['analysis']['explanation'])


if __name__ == '__main__':
    unittest.main()

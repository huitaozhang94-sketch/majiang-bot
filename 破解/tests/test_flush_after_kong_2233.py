"""A same-suit kong must not erase a strong flush direction."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C
import route as R


def case(at):
    rows = json.loads((ROOT/'tests/fixtures/flush_2233.json').read_text(encoding='utf8'))
    return next(r['body'] for r in rows if r['ts'].endswith(at))


class FlushAfterKong2233(unittest.TestCase):
    def test_real_kong_remains_part_of_flush_route_material(self):
        state = case('22:34:00')['state']; hand = C.hand_from_state(state)
        value, suit, note = R._score_flush(hand, R._suit_stats(hand), state, 0)
        self.assertGreater(value, 0)
        self.assertEqual(suit, 2)

    def test_same_shanten_same_live_outs_keep_flush_instead_of_throwing_nine_tiao(self):
        body = case('22:34:00'); original = copy.deepcopy(body)
        reply = C.decide_state(body)
        self.assertEqual(reply['tile_label'], 'Tile(wan,7)')
        self.assertEqual(reply['analysis']['shanten'], 1)
        options = {c['tile']: c for c in reply['analysis']['decision_candidates']}
        self.assertEqual(options['Tile(wan,7)']['live_outs'], 16)
        self.assertEqual(options['Tile(tiao,9)']['live_outs'], 16)
        self.assertEqual(reply['analysis']['route'], 'FLUSH')
        self.assertIn('副露', reply['analysis']['explanation'])
        self.assertFalse(reply['analysis']['value_chase'])
        self.assertEqual(body, original)

    def test_already_ready_with_three_side_tiles_is_not_forced_to_break_up(self):
        reply = C.decide_state(case('22:33:35'))
        self.assertEqual(reply['tile_label'], 'Tile(wan,8)')
        self.assertEqual(reply['analysis']['shanten'], 0)
        self.assertFalse(reply['analysis']['value_chase'])

    def test_mixed_or_unknown_declared_melds_cannot_support_flush_route(self):
        for melds in ([{'type': 'peng', 'tiles': [C.V.tile(0)]*3},
                       {'type': 'peng', 'tiles': [C.V.tile(18)]*3}],
                      [{'type': 'gang', 'tiles': []}]):
            with self.subTest(melds=melds):
                state = case('22:34:00')['state']; state['melds'] = melds
                h = C.hand_from_state(state)
                self.assertEqual(R._score_flush(h, R._suit_stats(h), state, 0)[0], 0)

    def test_safety_choice_outside_outs_limit_is_not_described_as_flush_preference(self):
        hand = [3, 5, 6, 8, 19, 20, 21, 23, 25, 25, 25]
        state = {'hand': [C.V.tile(c) for c in hand], 'my_index': 0,
                 'dingque_suit': 1, 'remaining_tiles': 25, 'is_my_turn': True,
                 'melds': [{'type': 'gang', 'tiles': [C.V.tile(22)]*4, 'from_who': 0}],
                 'river': [], 'discards': {}, 'opponent_melds': {}}
        risk = {c: 0 if c == 5 else 1 for c in set(hand)}
        with patch('defense.danger_table', return_value=risk), \
                patch('defense.threat_level', return_value=.9), \
                patch('infer.infer_all', return_value={}), \
                patch('infer.deal_in_risk', return_value={c: v/3.2 for c, v in risk.items()}):
            reply = C.decide_state({'state': state, 'available': ['discard']})
        options = {c['tile']: c for c in reply['analysis']['decision_candidates']}
        selected = options[reply['tile_label']]
        best_main = max(c['live_outs'] for c in options.values() if c['tile'].startswith('Tile(tiao,'))
        if best_main - selected['live_outs'] > 3:
            self.assertFalse(reply['analysis'].get('flush_intent'))
            self.assertNotIn('同向听候选中保留', reply['analysis']['plan']['reason'])

    def test_equal_risk_main_suit_option_is_not_penalized_into_six_outs_loss(self):
        hand = [3, 5, 6, 8, 19, 20, 21, 23, 25, 25, 25]
        state = {'hand': [C.V.tile(c) for c in hand], 'my_index': 0,
                 'dingque_suit': 1, 'remaining_tiles': 25, 'is_my_turn': True,
                 'melds': [{'type': 'gang', 'tiles': [C.V.tile(22)]*4, 'from_who': 0}],
                 'river': [], 'discards': {}, 'opponent_melds': {}}
        risk = {c: .1 if c in (5, 23) else 1 for c in set(hand)}
        with patch('defense.danger_table', return_value=risk), \
                patch('defense.threat_level', return_value=.9), \
                patch('infer.infer_all', return_value={}), \
                patch('infer.deal_in_risk', return_value={c: v/3.2 for c, v in risk.items()}):
            reply = C.decide_state({'state': state, 'available': ['discard']})
        options = {c['tile']: c for c in reply['analysis']['decision_candidates']}
        self.assertEqual(options['Tile(tiao,6)']['live_outs'], 20)
        self.assertEqual(options['Tile(wan,6)']['live_outs'], 14)
        self.assertEqual(reply['tile_label'], 'Tile(tiao,6)')


if __name__ == '__main__':
    unittest.main()

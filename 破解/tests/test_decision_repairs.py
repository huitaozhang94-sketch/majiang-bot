import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import defense as D
import infer as I
import decider as C
import mj_engine as E


def tile(c):
    return {'suit': c // 9, 'rank': c % 9 + 1}


class DecisionRepairs(unittest.TestCase):
    def test_flat_river_does_not_duplicate_discards(self):
        s = {'hand': [tile(4)], 'discards': {'1': [tile(4)]}, 'river': [tile(4)]}
        self.assertEqual(D.visible_counts(s)[4], 2)
        self.assertEqual(D.visible_counts(s), I.visible_counts(s))

    def test_flat_river_fallback_shared_by_inference(self):
        s = {'hand': [], 'river': [tile(4), tile(4)]}
        self.assertEqual(I.visible_counts(s).get(4), 2)

    def test_claimed_discard_only_counted_in_meld(self):
        s = {'hand': [], 'my_index': 0, 'discards': {'1': [tile(4)]}, 'river': [],
             'melds': [{'type': 'peng', 'from_who': 1, 'tiles': [tile(4)] * 3}]}
        self.assertEqual(D.visible_counts(s)[4], 3)
        del s['river']
        self.assertEqual(D.visible_counts(s)[4], 3)

    def test_supplementary_kong_uses_one_hand_tile_and_existing_meld(self):
        hand = E.parse_hand('1234569万1235筒')
        s = {'is_my_turn': True, 'remaining_tiles': 30,
             'melds': [{'type': 'peng', 'tiles': [tile(8)] * 3}]}
        response = C.decide_response(hand, 1, ['gang'], s)
        self.assertEqual(response.get('gang_kind'), 'bu')
        self.assertEqual(response['tile_label'], 'Tile(wan,9)')

    def test_self_draw_action_remains_zimo(self):
        hand = E.parse_hand('123456789万12355筒')
        response = C.decide_state({'state': {'hand': [tile(c) for c in hand],
                                            'dingque_suit': 2, 'is_my_turn': True},
                                  'available': ['zimo']})
        self.assertEqual(response['action_type'], 'zimo')

    def test_declining_gang_does_not_discard_outside_action_menu(self):
        hand = E.parse_hand('112233万44556678筒')
        result = C.decide_state({'state': {'hand': [tile(c) for c in hand],
                                           'is_my_turn': True}, 'available': ['gang', 'pass']})
        self.assertEqual(result['action_type'], 'guo')

    def test_opponent_tile_already_in_hand_is_still_exposed_kong(self):
        hand = E.parse_hand('11112589万234567筒')
        state = {'hand': [tile(c) for c in hand], 'is_my_turn': False,
                 'pending_tile': tile(0), 'dingque_suit': 2, 'remaining_tiles': 40}
        result = C.decide_state({'state': state, 'available': ['gang', 'peng', 'pass']})
        self.assertEqual(result.get('gang_kind'), 'ming')

    def test_string_suits_supported_everywhere(self):
        self.assertEqual(D.tile_code({'suit': 'tong', 'rank': 5}), 13)
        self.assertEqual(I._code({'suit': 'tiao', 'rank': 5}), 22)

    def test_historical_discard_not_absolute_safety(self):
        self.assertGreater(D.danger_for_seat(4, 1, {4}, {0: 3}, {4: 2}, 8, 3), 0)

    def test_opponents_declared_lack_suit_is_safe_for_that_opponent(self):
        state = {'my_index': 0, 'present_seats': [0, 1],
                 'dingque_suits': {'1': 0}, 'remaining_tiles': 8}
        danger, per_seat = D.danger_table(state, 0, candidates=[4, 17], per_seat=True)
        self.assertEqual(per_seat[4][1], 0)
        self.assertGreater(danger[4], 0)  # P2/P3 were not confirmed to have won.
        self.assertGreater(danger[17], 0)
        state['won_players'] = [2, 3]
        self.assertEqual(D.danger_table(state, 0, candidates=[4])[4], 0)

    def test_unknown_lack_state_does_not_rule_out_win(self):
        self.assertIsNone(I._lack_state(1, 2, [0, 1, 2], 8, 0))

    def test_old_discards_and_melds_not_safe_tiles(self):
        s = {'my_index': 0, 'discards': {'1': [tile(4)]},
             'opponent_melds': {'1': [{'type': 'peng', 'tiles': [tile(13)] * 3}]}}
        p = I.seat_profile(s, 1, 0)
        self.assertNotIn(4, p['safe_tiles'])
        self.assertNotIn(13, p['safe_tiles'])

    def test_all_waits_retained_for_risk_calculation(self):
        p = I.seat_profile({'my_index': 0, 'remaining_tiles': 10}, 1, 0)
        self.assertGreater(len(p['waits']), 8)

    def test_four_visible_copies_can_still_complete_opponent_sequence(self):
        waits = dict(I._waits_estimate(1, [], [], None, {4: 4}, 0, .5, None, None))
        self.assertGreater(waits.get(4, 0), 0)

    def test_dead_wait_excluded_from_response(self):
        hand = E.parse_hand('123456789万12355筒')
        s = {'hand': [tile(c) for c in hand], 'discards': {'1': [tile(13)] * 2}}
        # A discard leaves all four copies visible (two held before discard + two public).
        resp = C._discard_resp(13, hand, 0, state=s)
        self.assertNotIn('Tile(tong,5)', resp['analysis']['waits'])

    def test_state_aware_ukeire_excludes_dead_outs(self):
        hand = E.parse_hand('123456789万1235筒')
        self.assertEqual(E.ukeire(hand, 0, visible={c: 4 for c in range(34)}), 0)

    def test_missing_pending_tile_does_not_guess_peng(self):
        hand = E.parse_hand('112233万4455667筒')
        result = C.decide_response(hand, 0, ['peng'], {}, None)
        self.assertNotEqual(result['action_type'], 'peng')

    def test_unfinished_dingque_cannot_self_draw_win(self):
        hand = E.parse_hand('123456789万12355筒')
        result = C.decide_state({'state': {'hand': [tile(c) for c in hand],
                      'dingque_suit': 1, 'is_my_turn': True}, 'available': ['discard']})
        self.assertEqual(result['action_type'], 'discard')
        self.assertTrue(result['tile_label'].startswith('Tile(tong,'))

    def test_special_route_still_uses_risk_and_reports_it(self):
        hand = E.parse_hand('112233万44556678筒')
        s = {'hand': [tile(c) for c in hand], 'my_index': 0, 'remaining_tiles': 8}
        plan = {'route': 'SPECIAL', 'route_cn': '将对', 'target_fan': 8}
        with patch('route.plan_route', return_value=plan), \
             patch.object(D, 'danger_table', side_effect=lambda st, mi, candidates: {c: .8 for c in candidates}), \
             patch.object(D, 'threat_level', return_value=.9):
            result = C.decide_discard(hand, 0, s, ['discard'])
        an = result['analysis']; label = result['tile_label']
        self.assertIn('danger', an)
        self.assertGreater(an['tile_analysis'][label]['deal_in_risk'], 0)
        self.assertAlmostEqual(an['tile_analysis'][label]['deal_in_risk'], an['danger'][label], places=2)


if __name__ == '__main__':
    unittest.main()

"""Base fan regressions from the public round-7 hint and actual HuInfo.

These values exclude self-draw additions, caps and the number of payers.
"""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import mj_engine as E
import decision_value as V

FIXTURE = json.loads((ROOT / 'tests/fixtures/middle_tiles_round7.json').read_text(encoding='utf8'))


def tile(code):
    return {'suit': code // 9, 'rank': code % 9 + 1}


class MiddleTilesFanTests(unittest.TestCase):
    def test_real_round7_winning_hand_matches_public_huinfo(self):
        state = FIXTURE['state']
        hand = [V.tile_code(t) for t in state['hand']]
        hand.remove(V.tile_code(FIXTURE['discard']))
        hand.append(V.tile_code(FIXTURE['winning_tile']))
        groups = [[V.tile_code(t) for t in m['tiles']] for m in state['melds']]
        result = E.calc_fan(hand, 2, open_melds=groups)
        self.assertEqual(result['fan'], 2)
        self.assertEqual(result['types'], ['平胡', '根'])

    def test_real_round7_live_waits_preserve_copies_and_correct_value(self):
        state = copy.deepcopy(FIXTURE['state'])
        hand = [V.tile_code(t) for t in state['hand']]
        hand.remove(V.tile_code(FIXTURE['discard']))
        value = V.summary(hand, 2, state)
        self.assertEqual(value['waits'], {11: {'count': 4, 'fan': 2.0, 'name': '平胡+根'}})
        self.assertEqual(value['wait_value'], 8.0)

    def test_terminal_in_closed_hand_rejects_middle_bonus_even_with_pair5(self):
        result = E.calc_fan(E.parse_hand('123456万12345655筒'))
        self.assertNotIn('中张', result['types'])
        self.assertEqual(result['fan'], 2)  # 平胡 × 门清

    def test_all_simples_award_middle_bonus_for_pairs2_5_8(self):
        for rank in (2, 5, 8):
            with self.subTest(pair=rank):
                hand = E.parse_hand('234567万345678筒' + str(rank) * 2 + '万')
                result = E.calc_fan(hand)
                self.assertIn('中张', result['types'])
                self.assertEqual(result['fan'], 4)  # 平胡 × 门清 × 中张

    def test_terminal_in_each_declared_pung_or_kong_rejects_middle_bonus(self):
        for suit in range(3):
            # Rotate the two suits, keeping every negative example a legal hu.
            hand = [suit * 9 + rank - 1 for rank in (2, 3, 4, 5, 6, 7)]
            hand += [((suit + 1) % 3) * 9 + rank - 1 for rank in (3, 4, 5, 5, 5)]
            for rank in (1, 9):
                for size in (3, 4):
                    with self.subTest(suit=suit, rank=rank, size=size):
                        result = E.calc_fan(hand, 1, open_melds=[[suit * 9 + rank - 1] * size])
                        self.assertNotIn('中张', result['types'])

    def test_all_simples_declared_meld_retains_middle_bonus(self):
        hand = E.parse_hand('234567万34522筒')
        result = E.calc_fan(hand, 1, open_melds=[E.parse_hand('888筒')])
        self.assertEqual(result['fan'], 2)
        self.assertIn('中张', result['types'])

    def test_all_simples_seven_pairs_also_award_middle_bonus(self):
        result = E.calc_fan(E.parse_hand('223344万55667788筒'))
        self.assertIn('中张', result['types'])
        self.assertEqual(result['fan'], 16)  # 七对4 × 门清 × 中张

    def test_unknown_declared_tiles_cannot_establish_middle_bonus(self):
        result = E.calc_fan(E.parse_hand('234567万34555筒'), 1)
        self.assertNotIn('中张', result['types'])

    def test_room_switch_off_disables_menqing_and_middle_bonuses(self):
        hand = E.parse_hand('234567万34567855筒')
        for disabled in (0, False):
            with self.subTest(disabled=disabled):
                result = E.calc_fan(hand, room_options={'byMenQingZhongZhang': disabled})
                self.assertEqual(result['fan'], 1)
                self.assertNotIn('门清', result['types'])
                self.assertNotIn('中张', result['types'])

    def test_live_wait_fan_cache_separates_enabled_and_disabled_rooms(self):
        hand = E.parse_hand('234567万3456785筒')
        state = {'hand': [tile(c) for c in hand], 'dingque_suit': 2,
                 'melds': [], 'river': [], 'room_options': {}}
        V._fan.cache_clear()
        for options, expected_fan in (({}, 4.0), ({'byMenQingZhongZhang': 0}, 1.0),
                                      ({'byMenQingZhongZhang': 1}, 4.0),
                                      ({'byMenQingZhongZhang': False}, 1.0), ({}, 4.0)):
            with self.subTest(options=options):
                state['room_options'] = options
                wait = V.live_waits(hand, 0, state)[13]
                self.assertEqual(wait['count'], 2)  # one 5筒 in 345 and one singleton
                self.assertEqual(wait['fan'], expected_fan)


if __name__ == '__main__':
    unittest.main()

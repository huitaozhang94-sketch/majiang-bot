"""Concealed-kong value regressions from 22:34:10 native HuInfo.

Expected x4 is one root x2 and retained concealed-hand x2. These are
structural multipliers, without self-draw additions or payment counts.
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

FIXTURE = json.loads((ROOT / 'tests/fixtures/concealed_kong_223410.json').read_text(encoding='utf8'))


class ConcealedKongFanTests(unittest.TestCase):
    def setUp(self):
        self.state = copy.deepcopy(FIXTURE['hu_offer'])
        self.hand = [V.tile_code(t) for t in self.state['hand']]
        self.groups = [[V.tile_code(t) for t in m['tiles']] for m in self.state['melds']]
        self.win = self.hand + [18]  # 1条

    def test_real_hu_offer_wait_value_matches_x4_native_huinfo(self):
        waits = V.summary(self.hand, 1, self.state)['waits']
        self.assertEqual(waits[18], {'count': 2, 'fan': 4.0, 'name': '平胡+根+门清'})
        self.assertEqual(waits[21], {'count': 4, 'fan': 4.0, 'name': '平胡+根+门清'})

    def test_real_previous_discard_sees_retained_menqing_waits(self):
        state = copy.deepcopy(FIXTURE['before_discard'])
        hand = [V.tile_code(t) for t in state['hand']]
        options = V.discard_options(hand, 1, state)
        after7 = next(o for o in options if o['tile'] == 6)
        self.assertEqual(after7['waits'][18]['fan'], 4.0)
        self.assertEqual(after7['waits'][21]['fan'], 4.0)

    def test_engine_explicit_concealed_kong_retains_menqing(self):
        result = E.calc_fan(self.win, 1, open_melds=self.groups, declared_meld_kinds=['an'])
        self.assertEqual(result['fan'], 4)
        self.assertIn('门清', result['types'])

    def test_complete_winning_value_does_not_filter_the_fourth_visible_copy(self):
        self.state['river'].extend([{'suit': 2, 'rank': 1}] * 2)
        self.assertNotIn(18, V.live_waits(self.hand, 1, self.state))
        self.assertEqual(V.winning_value(self.win, 1, self.state),
                         {'fan': 4.0, 'name': '平胡+根+门清'})

    def test_complete_winning_value_keeps_incomplete_melds_conservative(self):
        self.state['melds'] = []
        value = V.winning_value(self.win, 1, self.state)
        self.assertEqual(value, {'fan': 1.0, 'name': '副露信息不足，保守估值'})

    def test_engine_unknown_or_open_kong_does_not_claim_menqing(self):
        for kinds in (None, [], ['ming'], ['bu'], ['peng'], ['unknown'], ['an', 'an']):
            with self.subTest(kinds=kinds):
                result = E.calc_fan(self.win, 1, open_melds=self.groups, declared_meld_kinds=kinds)
                self.assertEqual(result['fan'], 2)
                self.assertNotIn('门清', result['types'])

    def test_engine_concealed_kind_needs_all_four_known_identical_tiles(self):
        for groups in (None, [[22] * 3]):
            with self.subTest(groups=groups):
                result = E.calc_fan(self.win, 1, open_melds=groups, declared_meld_kinds=['an'])
                self.assertNotIn('门清', result['types'])

    def test_engine_all_groups_must_be_explicit_concealed_kongs(self):
        hand = E.parse_hand('234万67899条')
        groups = [E.parse_hand('5555条'), E.parse_hand('1111筒')]
        result = E.calc_fan(hand, 2, open_melds=groups, declared_meld_kinds=['an', 'an'])
        self.assertEqual(result['fan'], 8)  # 两根 x4, 门清 x2
        for kinds in (['an', 'ming'], ['an', 'bu'], ['an', None]):
            with self.subTest(kinds=kinds):
                result = E.calc_fan(hand, 2, open_melds=groups, declared_meld_kinds=kinds)
                self.assertEqual(result['fan'], 4)
                self.assertNotIn('门清', result['types'])

    def test_engine_room_switch_still_disables_concealed_hand_bonus(self):
        result = E.calc_fan(self.win, 1, open_melds=self.groups,
                            declared_meld_kinds=['an'], room_options={'byMenQingZhongZhang': 0})
        self.assertEqual(result['fan'], 2)
        self.assertNotIn('门清', result['types'])

    def test_live_unknown_sources_do_not_gain_menqing(self):
        for source in (None, '0', False, 1, -1):
            with self.subTest(source=source):
                self.state['melds'][0]['from_who'] = source
                wait = V.live_waits(self.hand, 1, self.state)[18]
                self.assertEqual(wait['fan'], 2.0)

    def test_live_seat_identity_must_also_be_strict_integer(self):
        for seat in (None, '0', False, 4):
            with self.subTest(seat=seat):
                self.state['my_index'] = seat
                self.assertEqual(V.live_waits(self.hand, 1, self.state)[18]['fan'], 2.0)

    def test_live_explicit_concealed_type_does_not_need_source(self):
        for kind in ('an', 'an_gang', 'angang', '暗杠'):
            with self.subTest(kind=kind):
                self.state['melds'][0].update(type=kind, from_who=None)
                self.assertEqual(V.live_waits(self.hand, 1, self.state)[18]['fan'], 4.0)

    def test_live_explicit_open_types_override_self_source(self):
        for kind in ('peng', 'ming', 'ming_gang', 'bu', 'bu_gang', 'unknown'):
            with self.subTest(kind=kind):
                self.state['melds'][0]['type'] = kind
                self.assertEqual(V.live_waits(self.hand, 1, self.state)[18]['fan'], 2.0)

    def test_live_explicit_open_kong_metadata_overrides_legacy_self_source(self):
        for metadata in ({'gang_kind': 'bu'}, {'kind': 'ming'}, {'concealed': False},
                         {'gang_kind': 'bu', 'concealed': True}):
            with self.subTest(metadata=metadata):
                state = copy.deepcopy(self.state)
                state['melds'][0].update(metadata)
                self.assertEqual(V.live_waits(self.hand, 1, state)[18]['fan'], 2.0)

    def test_live_explicit_dark_kong_metadata_does_not_need_source(self):
        for metadata in ({'gang_kind': 'an'}, {'kind': 'an'}, {'concealed': True}):
            with self.subTest(metadata=metadata):
                state = copy.deepcopy(self.state)
                state['melds'][0].update(from_who=None, **metadata)
                self.assertEqual(V.live_waits(self.hand, 1, state)[18]['fan'], 4.0)

    def test_supplementary_kong_successor_stays_open_for_wait_scoring(self):
        code = self.groups[0][0]
        self.state['melds'][0].update(type='peng', tiles=[V.tile(code)] * 3)
        after, groups, successor = V.kong_state(self.hand + [code], 1, code, 'bu', self.state)
        self.assertEqual(successor['melds'][0]['gang_kind'], 'bu')
        self.assertEqual(V.live_waits(after, groups, successor)[18]['fan'], 2.0)

    def test_live_self_source_three_tile_group_is_still_open(self):
        self.state['melds'][0]['tiles'] = self.state['melds'][0]['tiles'][:3]
        self.assertEqual(V.live_waits(self.hand, 1, self.state)[18]['fan'], 1.0)

    def test_live_cache_separates_concealed_open_and_room_off_values(self):
        V._fan.cache_clear()
        for source, switch, expected in ((0, 1, 4.0), (1, 1, 2.0), (0, 0, 2.0),
                                          (0, 1, 4.0), (None, 1, 2.0)):
            with self.subTest(source=source, switch=switch):
                self.state['melds'][0]['from_who'] = source
                self.state['room_options']['byMenQingZhongZhang'] = switch
                self.assertEqual(V.live_waits(self.hand, 1, self.state)[18]['fan'], expected)


if __name__ == '__main__':
    unittest.main()

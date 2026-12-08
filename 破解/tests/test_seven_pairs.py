import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'srv'))
import mj_engine as E
import route
try:
    import seven_pairs
except ModuleNotFoundError as exc:
    if exc.name != 'seven_pairs':
        raise
    seven_pairs = None


def tiles(spec, strings=False):
    return [{'suit': ('wan', 'tong', 'tiao')[c // 9] if strings else c // 9,
             'rank': c % 9 + 1} for c in E.parse_hand(spec)]


def state(spec, **extra):
    result = {'hand': tiles(spec), 'my_index': 0, 'melds': [], 'river': [],
              'dingque_suit': 2}
    result.update(extra)
    return result


def recorded_state(line):
    source = ROOT / 'diagnostics/20261113_qidui_review/decide_20261113.jsonl'
    return json.loads(source.read_text(encoding='utf8').splitlines()[line - 1])['body']['state']


class SevenPairsProfile(unittest.TestCase):
    def profile(self, hand, **kwargs):
        self.assertIsNotNone(seven_pairs, 'shared seven-pairs profile is required')
        return seven_pairs.profile(hand, **kwargs)

    def test_quad_counts_as_two_pairs_triplet_as_one(self):
        p = self.profile(E.parse_hand('111223666677条35筒'))
        self.assertEqual((p['pairs'], p['quads'], p['shanten']), (5, 1, 1))
        self.assertTrue(p['near'])

    def test_six_pairs_are_ready_in_both_turn_phases(self):
        for hand in ('111223344万3377筒', '111223344万33677筒'):
            with self.subTest(hand=hand):
                p = self.profile(E.parse_hand(hand))
                self.assertEqual((p['pairs'], p['shanten']), (6, 0))
                self.assertTrue(p['near'])

    def test_real_six_pair_waits_only_add_pairs(self):
        for line in (76, 79):
            s = recorded_state(line)
            p = self.profile(s['hand'], state=s)
            self.assertEqual(p['improving_tiles'], {0: 1, 14: 3})

    def test_real_130_has_live_pair_improvements(self):
        s = recorded_state(130)
        p = self.profile(s['hand'], state=s)
        self.assertEqual(p['improving_tiles'], {18: 1, 20: 1, 11: 3, 13: 2})

    def test_completed_dragon_pairs_need_no_further_improvements(self):
        p = self.profile(E.parse_hand('11112233万445566筒'))
        self.assertEqual((p['pairs'], p['quads'], p['shanten']), (7, 1, -1))
        self.assertTrue(p['complete'])
        self.assertTrue(p['viable'])
        self.assertEqual(p['improving_tiles'], {})

    def test_melds_disqualify_even_with_stale_fourteen_tile_hand(self):
        hand = E.parse_hand('111223344万33677筒')
        for kw in ({'meld_k': 1}, {'state': {'melds': [{'type': 'an_gang', 'tiles': tiles('9999条')}]}}):
            with self.subTest(kw=kw):
                p = self.profile(hand, **kw)
                self.assertFalse(p['eligible'])
                self.assertFalse(p['near'])
                self.assertFalse(p['viable'])

    def test_dead_wait_does_not_protect_pairs(self):
        s = state('111223344万3377筒', river=tiles('1万'))
        p = self.profile(s['hand'], state=s)
        self.assertEqual(p['improving_tiles'], {})
        self.assertFalse(p['viable'])
        self.assertFalse(p['near'])

    def test_dingque_pair_cannot_be_kept_as_ready_hand(self):
        s = state('112233万4455筒667条')
        p = self.profile(s['hand'], state=s)
        self.assertFalse(p['near'])
        self.assertFalse(p['viable'])
        self.assertNotIn(24, p['improving_tiles'])

    def test_three_suit_pairs_cannot_be_legal_win_without_dingque(self):
        s = state('112233万4455筒667条', dingque_suit=None)
        p = self.profile(s['hand'], state=s)
        self.assertFalse(p['near'])
        self.assertFalse(p['viable'])

    def test_single_dingque_can_be_discarded_but_does_not_lock_current_route(self):
        s = state('112233万4455667筒9条')
        p = self.profile(s['hand'], state=s)
        self.assertEqual(p['improving_tiles'], {15: 3})
        self.assertTrue(p['viable'])
        self.assertFalse(p['near'])

    def test_inventory_uses_supplied_hand_without_recounting_river_mirror(self):
        s = state('111223344万33677筒', river=tiles('6筒'), discards={'1': tiles('6筒')},
                  opponent_hands={'1': tiles('66筒')})
        before = copy.deepcopy(s)
        p = self.profile(E.parse_hand('111223344万3377筒'), state=s)
        self.assertEqual(p['improving_tiles'], {0: 1})
        p = self.profile(s['hand'], state=s)
        self.assertEqual(p['improving_tiles'], {0: 1, 14: 2})
        self.assertEqual(s, before)

    def test_invalid_counts_and_incomplete_snapshots_are_ineligible(self):
        for hand in (E.parse_hand('1111122334455万'), E.parse_hand('1122334455万')):
            with self.subTest(hand=hand):
                p = self.profile(hand)
                self.assertFalse(p['eligible'])
                self.assertFalse(p['near'])


class SevenPairsRoutes(unittest.TestCase):
    def test_real_130_keeps_five_pair_dragon_route_over_speculative_qingdui(self):
        p = route.plan_route(recorded_state(130))
        self.assertEqual(p['route'], 'QIDUI')
        self.assertEqual(p['route_cn'], '龙七对')
        self.assertEqual(p['target_fan'], 8)
        self.assertIn('5对', p['reason'])

    def test_six_pairs_described_as_ready(self):
        p = route.plan_route(recorded_state(76))
        self.assertEqual(p['route'], 'QIDUI')
        self.assertIn('听牌', p['reason'])
        self.assertNotIn('1向听', p['reason'])
        self.assertEqual(p['target_fan'], 4)

    def test_string_suits_choose_same_route(self):
        s = recorded_state(130)
        p = route.plan_route(s)
        s['hand'] = tiles('111223666677条35筒', strings=True)
        self.assertEqual(route.plan_route(s), p)

    def test_melds_forbid_route_despite_stale_hand(self):
        s = recorded_state(76)
        s['melds'] = [{'type': 'an_gang', 'tiles': tiles('9999条')}]
        self.assertNotEqual(route.plan_route(s)['route'], 'QIDUI')

    def test_dead_wait_route_is_not_locked(self):
        s = state('111223344万3377筒', river=tiles('1万'))
        self.assertNotEqual(route.plan_route(s)['route'], 'QIDUI')

    def test_forbidden_suits_do_not_lock_route(self):
        for dq in (2, None):
            s = state('112233万4455筒667条', dingque_suit=dq)
            self.assertNotEqual(route.plan_route(s)['route'], 'QIDUI')

    def test_preserved_quad_target_remains_base_multiplier(self):
        p = route.plan_route(state('11112233445566万'))
        self.assertEqual(p['route'], 'QIDUI')
        self.assertEqual(p['route_cn'], '清龙七对')
        self.assertEqual(p['target_fan'], 32)

    def test_all_258_dragon_pairs_use_existing_engine_base_pattern(self):
        p = route.plan_route(state('2222555588万2255筒'))
        self.assertEqual(p['route'], 'QIDUI')
        self.assertEqual(p['route_cn'], '将七对')
        self.assertEqual(p['target_fan'], 16)


if __name__ == '__main__':
    unittest.main()

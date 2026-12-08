"""Small-pool combinatorial checks independent of the forward evaluator."""
import copy
import importlib
import json
import random
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import mj_engine as E
import decision_value as V


def state(hand, melds=None, lack=2):
    return {'hand': [V.tile(c) for c in hand], 'melds': melds or [],
            'dingque_suit': lack, 'my_index': 0, 'remaining_tiles': 30}


def visible_from_pool(pool):
    return {c: 4 - pool.count(c) for c in range(27)}


def brute_probability(rest, st, pool, draws=2):
    """Enumerate labelled physical copies. Discard chosen before second draw."""
    mk = len(st['melds'])
    if not draws or not pool:
        return 0.0
    total = 0.0
    for i, first in enumerate(pool):
        drawn = rest + [first]
        if E.is_hu(drawn, mk) and V.legal_suits(drawn, st):
            total += 1.0
            continue
        if draws == 1 or len(pool) == 1:
            continue
        next_pool = pool[:i] + pool[i + 1:]
        forced = {c for c in drawn if c // 9 == st['dingque_suit']}
        wins = []
        for discard in forced or set(drawn):
            after = list(drawn); after.remove(discard)
            wins.append(sum(E.is_hu(after + [c], mk) and V.legal_suits(after + [c], st)
                            for c in next_pool) / len(next_pool))
        total += max(wins, default=0.0)
    return total / len(pool)


class ContinuationSearchTests(unittest.TestCase):
    def setUp(self):
        # A clear missing-capability failure before implementation, not ImportError.
        self.assertTrue((ROOT / 'srv/continuation_search.py').exists(),
                        'complete two-draw continuation evaluator is missing')
        self.search = importlib.import_module('continuation_search')

    def check_case(self, text, discards, pool, melds=None, lack=2, draws=2):
        hand = E.parse_hand(text)
        st = state(hand, melds, lack)
        visible = visible_from_pool(pool)
        self.assertTrue(all(visible[c] >= hand.count(c) for c in hand))
        saved = copy.deepcopy((hand, st, visible, discards))
        result = self.search.evaluate_discards(hand, len(st['melds']), st, visible,
                                                discards, draws=draws)
        self.assertTrue(result['complete'])
        for c in discards:
            rest = list(hand); rest.remove(c)
            metric = result['candidates'][c]
            expected = brute_probability(rest, st, pool, draws)
            self.assertAlmostEqual(metric['self_draw_chance'], expected)
            self.assertGreaterEqual(metric['fan_value'], expected)
        self.assertEqual((hand, st, visible, discards), saved)
        return result

    def test_full_two_draw_tree_matches_physical_copy_enumeration(self):
        # Discard5/8筒: one away, different first-draw continuations.
        self.check_case('123456789万12578筒', [13, 16], [11, 11, 12, 14, 15, 17, 18])

    def test_nonwinning_first_draw_mass_is_retained(self):
        r = self.check_case('123456789万12358筒', [16], [13, 13, 18])
        self.assertAlmostEqual(r['candidates'][16]['self_draw_chance'], 1.0)
        r = self.check_case('123456789万12358筒', [16], [13, 18, 19])
        self.assertAlmostEqual(r['candidates'][16]['self_draw_chance'], 2 / 3)

    def test_discard_is_not_put_back_in_the_pool(self):
        self.check_case('123456789万12578筒', [13, 16], [11, 12, 14, 15])

    def test_seven_pairs_and_four_copies(self):
        self.check_case('11112244万55668筒9条', [26], [16, 16, 18, 19])

    def test_open_meld_and_forced_lack_discard(self):
        melds = [{'type': 'peng', 'tiles': [V.tile(0)] * 3}]
        self.check_case('234567万125筒89条', [25, 26], [11, 13, 18, 18], melds=melds)

    def test_zero_and_one_draw_windows(self):
        for draws in (0, 1):
            self.check_case('123456789万12358筒', [16], [13, 18, 19], draws=draws)

    def test_candidate_order_does_not_change_results(self):
        a = self.check_case('123456789万12578筒', [13, 16], [11, 12, 14, 15])
        b = self.check_case('123456789万12578筒', [16, 13], [11, 12, 14, 15])
        self.assertEqual(a['candidates'], b['candidates'])

    def test_deadline_discards_entire_group(self):
        hand = E.parse_hand('123456789万12578筒')
        result = self.search.evaluate_discards(hand, 0, state(hand), {}, [13, 16], deadline=0)
        self.assertIsNone(result)

    def test_late_engine_result_is_not_committed(self):
        hand = E.parse_hand('123456789万12578筒')
        now = [0.0]
        original = E.xiangting
        def late(*args, **kwargs):
            now[0] = 2.0
            return original(*args, **kwargs)
        with patch.object(self.search, 'monotonic', side_effect=lambda: now[0]), \
             patch.object(E, 'xiangting', side_effect=late):
            result = self.search.evaluate_discards(hand, 0, state(hand), {}, [13, 16], deadline=1)
        self.assertIsNone(result)

    def test_illegal_initial_discard_rejected(self):
        hand = E.parse_hand('123456789万1257筒8条')
        with self.assertRaises(ValueError):
            self.search.evaluate_discards(hand, 0, state(hand), {}, [13])

    def test_dominance_guard_blocks_chance_for_risk_trade(self):
        m = {0: {'self_draw_chance': .1, 'fan_value': .4},
             1: {'self_draw_chance': .2, 'fan_value': .4}}
        choose = self.search.dominating_choice
        self.assertEqual(choose(0, m, {0: 8, 1: 8}, {0: .2, 1: .2}, {0: .3, 1: .3}), 1)
        self.assertEqual(choose(0, m, {0: 8, 1: 7}, {0: .2, 1: .2}, {0: .3, 1: .3}), 0)
        self.assertEqual(choose(0, m, {0: 8, 1: 8}, {0: .2, 1: .21}, {0: .3, 1: .3}), 0)
        self.assertEqual(choose(0, m, {0: 8, 1: 8}, {0: .2, 1: .2}, {0: .3, 1: .31}), 0)
        m[1]['fan_value'] = .39
        self.assertEqual(choose(0, m, {0: 8, 1: 8}, {0: .2, 1: .2}, {0: .3, 1: .3}), 0)

    def test_hidden_hands_are_not_read(self):
        h = E.parse_hand('123456789万12578筒')
        st = state(h)
        vis = visible_from_pool([11, 12, 14, 15])
        before = self.search.evaluate_discards(h, 0, st, vis, [13, 16])
        st['opponent_hands'] = {'1': [V.tile(13)] * 13}
        st['wall'] = [V.tile(0)] * 40
        self.assertEqual(before, self.search.evaluate_discards(h, 0, st, vis, [13, 16]))

    def test_seeded_near_complete_hands_against_independent_tree(self):
        rng = random.Random(1311)
        base = E.parse_hand('123456789万12355筒')
        for _ in range(24):
            h = base.copy()
            for _ in range(2):
                h.pop(rng.randrange(len(h)))
                choices = [c for c in range(18) if h.count(c) < 4]
                h.append(rng.choice(choices))
            available = [c for c in range(27) for _ in range(4 - h.count(c))]
            pool = rng.sample(available, 6)
            st = state(h)
            candidates = sorted(set(h))[::3]
            result = self.search.evaluate_discards(h, 0, st, visible_from_pool(pool), candidates)
            for c in candidates:
                rest = h.copy(); rest.remove(c)
                self.assertAlmostEqual(result['candidates'][c]['self_draw_chance'],
                                       brute_probability(rest, st, pool))


class SearchIntegrationTests(unittest.TestCase):
    def body(self):
        h = E.parse_hand('123456789万12578筒')
        return {'state': dict(state(h), is_my_turn=True), 'available': ['discard']}

    def test_one_away_search_is_explained(self):
        import decider as C
        result = C.decide_state(self.body())
        search = result['analysis'].get('continuation_search') or {}
        self.assertTrue(search.get('complete'), 'one-away evaluation is not connected')
        self.assertEqual(len(search['candidates']), len(result['analysis']['decision_candidates']))
        text = result['analysis']['explanation']
        self.assertIn('两摸', text)
        self.assertIn('不含对手放炮', text)
        self.assertLessEqual(len(text), 480)

    def test_unknown_wall_never_fabricates_search_probability(self):
        import decider as C
        body = self.body(); body['state'].pop('remaining_tiles')
        result = C.decide_state(body)
        self.assertEqual(result['analysis']['continuation_search']['status'], 'unknown_wall')
        self.assertNotIn('两摸自摸', result['analysis']['explanation'])

    def test_timed_out_group_has_no_partial_ranking(self):
        import decider as C
        import continuation_search as CS
        with patch.object(CS, 'evaluate_discards', return_value=None):
            result = C.decide_state(self.body())
        model = result['analysis']['continuation_search']
        self.assertEqual(model['status'], 'timeout')
        self.assertFalse(model.get('changed', False))
        self.assertFalse(result['analysis']['lookahead_used'])

    def test_legal_hu_is_never_deferred_for_search(self):
        import decider as C
        import continuation_search as CS
        body = self.body()
        body['state']['hand'] = [V.tile(c) for c in E.parse_hand('123456789万12355筒')]
        with patch.object(CS, 'evaluate_discards', side_effect=AssertionError('must hu before search')):
            self.assertEqual(C.decide_state(body)['action_type'], 'zimo')

    def test_real_same_suit_kong_keeps_flush_and_explains_equal_progress(self):
        import decider as C
        record = json.loads((ROOT / 'srv/decide_log/decide_20261112.jsonl').read_text(
            encoding='utf8').splitlines()[359])
        self.assertEqual(record['ts'], '2026-11-12 18:21:56')
        result = C.decide_state(record['body'])
        # This same-suit declared kong previously disappeared from the flush
        # profile. Restoring it preserves the main suit at the same shanten.
        self.assertEqual(result['tile_label'], 'Tile(wan,6)')
        search = result['analysis']['continuation_search']
        self.assertTrue(search['complete'])
        self.assertAlmostEqual(search['candidates']['Tile(tong,7)']['self_draw_chance'], 80 / (88 * 87))
        self.assertAlmostEqual(search['candidates']['Tile(wan,6)']['self_draw_chance'], 96 / (88 * 87))
        self.assertTrue(result['analysis']['flush_intent']['same_shanten'])
        self.assertIn('同向听内保留筒', result['analysis']['explanation'])
        self.assertGreater(result['analysis']['danger']['Tile(wan,6)'],
                           result['analysis']['danger']['Tile(tong,7)'])
        self.assertLessEqual(len(result['analysis']['explanation']), 480)


if __name__ == '__main__':
    unittest.main()

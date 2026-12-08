import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import infer as I
import strategy_value as S
import decision_value as V
import mj_engine as E

ROWS = [json.loads(x) for x in (ROOT / 'diagnostics/20261113-live-0108/decisions.jsonl').read_text(encoding='utf8').splitlines()]


def case(at):
    return copy.deepcopy(next(r['body'] for r in ROWS if r['ts'].endswith(at)))


class FlushRiskRepairs(unittest.TestCase):
    def test_second_real_round_values_flush_with_equal_shanten(self):
        source = ROOT / 'diagnostics/20261113-live-0121/first_auto_discard_2tong.json'
        body = json.loads(source.read_text(encoding='utf8'))['record']['body']
        original = copy.deepcopy(body)
        answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(tiao,8)')
        self.assertEqual(answer['analysis']['shanten'], 1)
        self.assertEqual(answer['analysis']['route'], 'FLUSH')
        self.assertEqual(answer['analysis']['flush_comparison']['baseline_shanten'], 1)
        candidates = {c['tile']: c for c in answer['analysis']['decision_candidates']}
        # A non-admitted flush option still needs its real same-window value.
        self.assertAlmostEqual(candidates['Tile(tiao,6)']['window_attack'], .18262, places=4)
        self.assertLess(candidates['Tile(tong,2)']['window_attack'], candidates['Tile(tiao,8)']['window_attack'])
        self.assertEqual(body, original)

    def test_real_twelve_wan_hand_compares_flush_before_breaking_pair(self):
        body = case('01:09:34'); original = copy.deepcopy(body)
        answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(tiao,1)')
        self.assertEqual(answer['analysis']['shanten'], 1)
        self.assertEqual(answer['analysis']['route'], 'FLUSH')
        self.assertFalse(answer['analysis']['defensive_escape'])
        self.assertTrue(answer['analysis']['value_chase'])
        self.assertEqual(body, original)

    def test_late_hand_does_not_leave_live_ready_for_flush(self):
        body = case('01:09:34'); body['state']['remaining_tiles'] = 12
        answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(wan,1)')
        self.assertEqual(answer['analysis']['shanten'], 0)

    def test_high_threat_does_not_chase_flush(self):
        body = case('01:09:34')
        with patch('defense.threat_level', return_value=.9):
            answer = C.decide_state(body)
        self.assertEqual(answer['analysis']['shanten'], 0)

    def test_wide_ready_wait_is_not_abandoned_for_same_flush_shape(self):
        body = case('01:09:34')
        body['state']['hand'][-2:] = [{'suit': 2, 'rank': 3}, {'suit': 2, 'rank': 4}]
        answer = C.decide_state(body)
        self.assertEqual(answer['analysis']['shanten'], 0)
        self.assertGreaterEqual(sum(answer['analysis']['waits'].values()), 7)
        self.assertFalse(answer['analysis']['value_chase'])

    def test_real_ready_hand_accounts_for_suspected_flush_loss_pressure(self):
        answer = C.decide_state(case('01:10:15'))
        self.assertEqual(answer['tile_label'], 'Tile(tiao,2)')
        self.assertEqual(answer['analysis']['shanten'], 0)
        self.assertEqual(answer['analysis']['waits'], {'Tile(tiao,4)': 4})

    def test_absent_flush_signal_still_accounts_for_public_kong_roots(self):
        body = case('01:10:15'); profiles = I.infer_all(body['state'], 3)
        for p in profiles.values():
            p['main_suit'] = None; p['main_conf'] = 0
        with patch('infer.infer_all', return_value=profiles):
            answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(tiao,2)')
        evidence = answer['analysis']['value_model']['risk_pressure']
        self.assertTrue(any(p['severity_breakdown']['public_roots'] for p in evidence['Tile(tiao,5)'].values()))
        self.assertTrue(all(p['severity_breakdown']['flush_evidence_weight'] == 0 for p in evidence['Tile(tiao,5)'].values()))

    def test_ready_fast_plan_does_not_display_abandoned_special_target(self):
        body = case('01:09:39'); body['state']['remaining_tiles'] = 12
        answer = C.decide_state(body)
        plan = answer['analysis']['plan']
        self.assertEqual(plan['route'], 'FAST')
        self.assertEqual(plan['target_fan'], 1)
        self.assertNotIn('清对', json.dumps(plan, ensure_ascii=False))

    def test_ready_value_uses_finite_pool_and_same_horizon(self):
        v = {'waits': {0: {'count': 3, 'fan': 2}}, 'wait_value': 6}
        self.assertAlmostEqual(S.ready_value(v, 77, 2), 2 * (1 - 74 * 73 / (77 * 76)))
        self.assertEqual(S.ready_value(v, 77, 0), 0)
        self.assertEqual(S.ready_value(v, 0, 4), 0)

    def test_flush_does_not_win_unfair_two_draw_comparison(self):
        s = case('01:09:34')['state']; hand = C.hand_from_state(s); vis = C.visible_counts(s)
        rest = hand.copy(); rest.remove(18)
        paths = S.flush_continuations(rest, 0, s, vis, 0)
        self.assertEqual(sum(p['copies'] for p in paths), 14)
        self.assertAlmostEqual(S.flush_value(paths, 77, 2), 800 / (77 * 76))
        baseline = hand.copy(); baseline.remove(0)
        value = V.summary(baseline, 0, s, vis)
        self.assertLess(S.flush_value(paths, 77, 2), S.ready_value(value, 77, 2))
        self.assertGreater(S.flush_value(paths, 77, 3), S.ready_value(value, 77, 3) * S.FLUSH_MARGIN)

    def test_flush_draw_consumes_inventory_without_mutation(self):
        s = case('01:09:34')['state']; hand = C.hand_from_state(s); vis = C.visible_counts(s)
        before = copy.deepcopy((s, vis)); hand.remove(18)
        paths = S.flush_continuations(hand, 0, s, vis, 0)
        one = next(p for p in paths if p['draw'] == 0)
        self.assertEqual(one['copies'], 2)
        self.assertEqual(one['value']['waits'][0]['count'], 1)
        self.assertEqual((s, vis), before)

    def test_dead_and_cross_suit_meld_flush_paths_are_rejected(self):
        s = case('01:09:34')['state']; hand = C.hand_from_state(s); hand.remove(18)
        self.assertEqual(S.flush_continuations(hand, 0, s, {c: 4 for c in range(27)}, 0), [])
        s['melds'] = [{'tiles': [{'suit': 1, 'rank': 1}] * 3}]
        self.assertEqual(S.flush_continuations(hand, 0, s, {}, 0), [])

    def test_unknown_or_malformed_meld_cannot_prove_flush(self):
        hand = E.parse_hand('112233445万5筒')
        for groups in ([], [{'type': 'peng', 'tiles': []}],
                       [{'type': 'peng', 'tiles': [{'suit': 0, 'rank': 7}] * 2}],
                       [{'type': 'peng', 'tiles': [{'suit': 0, 'rank': n} for n in (2, 4, 7)]}]):
            with self.subTest(groups=groups):
                s = {'hand': [V.tile(c) for c in hand], 'melds': groups, 'dingque_suit': 2}
                self.assertEqual(S.flush_continuations(hand, 1, s, V.inventory(hand, s), 0), [])

    def test_expired_flush_search_preserves_ready_fallback(self):
        body = case('01:09:34')
        with patch.object(S, 'monotonic', return_value=float('inf')):
            answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(wan,1)')
        self.assertFalse(answer['analysis']['value_chase'])

    def test_risk_pressure_excludes_winners_and_declared_lack(self):
        s = case('01:10:15')['state']; profiles = I.infer_all(s, 3)
        pressure, detail = S.loss_pressure(s, 3, [0, 19, 22], profiles)
        self.assertEqual(detail[22][0]['pressure'], 0)  # P0 lacks bamboo.
        self.assertEqual(detail[0][1]['pressure'], 0)   # P1 lacks characters.
        self.assertGreater(pressure[22], pressure[19])
        s['won_players'] = [1]
        _, detail = S.loss_pressure(s, 3, [22], profiles)
        self.assertNotIn(1, detail[22])


if __name__ == '__main__':
    unittest.main()

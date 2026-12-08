"""Public-only regressions; no terminal hands or realized payout fit the policy."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import strategy_value as S


def meld(code, n=4):
    return {'type': 'gang' if n == 4 else 'peng',
            'tiles': [{'suit': code // 9, 'rank': code % 9 + 1} for _ in range(n)]}


class EveningLossPressureTests(unittest.TestCase):
    def state(self):
        # R12 19:05:01 public facts: P3 has 3333/5555 wan; lack=tiao.
        return {'my_index': 0, 'won_players': [1, 2], 'remaining_tiles': 30,
                'dingque_suits': {'3': 2}, 'discards': {}, 'hand': [],
                'opponent_melds': {'3': [meld(2), meld(4)]}}

    def test_two_public_kongs_raise_off_flush_severity_without_changing_risk(self):
        state = self.state(); original = copy.deepcopy(state)
        profiles = {3: {'main_suit': 0, 'main_conf': .55}}
        pressure, detail = S.loss_pressure(state, 0, [10, 24], profiles)
        self.assertEqual(detail[10][3]['severity'], 4)
        self.assertEqual(detail[24][3]['relative_risk'], 0)
        self.assertEqual(pressure[24], 0)
        self.assertAlmostEqual(pressure[10], detail[10][3]['relative_risk'] * 4)
        self.assertEqual(detail[10][3]['severity_breakdown']['public_roots'], 2)
        self.assertEqual(state, original)

    def test_two_triplets_do_not_prove_all_triplets(self):
        state = self.state(); state['opponent_melds']['3'] = [meld(2, 3), meld(4, 3)]
        _, detail = S.loss_pressure(state, 0, [10], {})
        self.assertEqual(detail[10][3]['severity'], 1)

    def test_four_triplets_prove_all_triplets_and_single_pair_wait_structure(self):
        state = self.state()
        state['opponent_melds']['3'] = [meld(c, 3) for c in (0, 3, 9, 12)]
        _, detail = S.loss_pressure(state, 0, [10], {})
        self.assertEqual(detail[10][3]['severity'], 2)
        b = detail[10][3]['severity_breakdown']
        self.assertEqual(b['all_triplets_factor'], 2)
        self.assertTrue(b['single_pair_wait'])

    def test_mixed_exposed_suits_disprove_stale_flush_profile(self):
        state = self.state(); state['opponent_melds']['3'] = [meld(2, 3), meld(11, 3)]
        _, detail = S.loss_pressure(state, 0, [1], {3: {'main_suit': 0, 'main_conf': 1}})
        self.assertEqual(detail[1][3]['severity'], 1)

    def test_flush_and_roots_compose_with_explicit_evidence_weights(self):
        _, detail = S.loss_pressure(self.state(), 0, [1], {3: {'main_suit': 0, 'main_conf': .55}})
        self.assertAlmostEqual(detail[1][3]['severity'], 4 * (1 + 3 * .55))

    def test_invalid_and_duplicate_quads_do_not_inflate_roots(self):
        state = self.state()
        invalid = meld(2); invalid['tiles'][-1]['rank'] = 8
        state['opponent_melds']['3'] = [meld(4), meld(4), invalid, meld(8, 2)]
        _, detail = S.loss_pressure(state, 0, [10], {})
        self.assertEqual(detail[10][3]['severity'], 2)
        self.assertEqual(detail[10][3]['severity_breakdown']['public_roots'], 1)

    def test_multiplayer_pressure_adds_and_ignores_winners(self):
        state = self.state(); state['won_players'] = [2]
        state['opponent_melds']['1'] = [meld(13)]
        state['opponent_melds']['2'] = [meld(15)]
        pressure, detail = S.loss_pressure(state, 0, [10], {})
        self.assertEqual(set(detail[10]), {1, 3})
        self.assertEqual(detail[10][1]['severity'], 2)
        self.assertAlmostEqual(pressure[10], sum(e['pressure'] for e in detail[10].values()))

    def test_unknown_hidden_hands_never_change_value(self):
        state = self.state()
        expected = S.loss_pressure(state, 0, [10], {})
        state['opponent_hands'] = {3: [0] * 13}
        state['allies_hands'] = {3: [26] * 13}
        self.assertEqual(S.loss_pressure(state, 0, [10], {}), expected)


if __name__ == '__main__':
    unittest.main()

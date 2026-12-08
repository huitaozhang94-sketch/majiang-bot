import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import strategy_value as S


class ForcedDiscardRisk(unittest.TestCase):
    def setUp(self):
        self.body = json.loads((ROOT / 'srv/decide_log/decide_20261113.jsonl').read_text(encoding='utf8').splitlines()[490])['body']

    def test_forced_suit_compares_risk_even_when_rank_order_disagrees(self):
        for remaining in (50, 8):
            body = copy.deepcopy(self.body)
            body['state']['remaining_tiles'] = remaining
            with self.subTest(remaining=remaining), patch('defense.threat_level', return_value=.9), patch.object(S, 'loss_pressure', return_value=(
                    {21: .1, 23: .4, 25: .9}, {})):
                result = C.decide_state(body)
                self.assertEqual(result['tile_label'], 'Tile(tiao,4)')
                self.assertEqual({c['tile'] for c in result['analysis']['forced_discard_candidates']},
                                 {'Tile(tiao,4)', 'Tile(tiao,6)', 'Tile(tiao,8)'})

    def test_actual_0135_frame_has_no_public_basis_to_avoid_eight(self):
        saved = copy.deepcopy(self.body)
        result = C.decide_state(self.body)
        self.assertEqual(result['tile_label'], 'Tile(tiao,8)')
        self.assertEqual(self.body, saved)
        options = result['analysis']['forced_discard_candidates']
        self.assertEqual(options[0]['tile'], 'Tile(tiao,8)')
        self.assertLess(options[0]['loss_pressure'], options[-1]['loss_pressure'])
        self.assertIn('缺门内', result['analysis']['explanation'])

    def test_all_opponents_lack_this_suit_have_zero_pressure(self):
        self.body['state']['dingque_suits'] = {str(i): 2 for i in range(4)}
        result = C.decide_state(self.body)
        self.assertEqual(result['tile_label'], 'Tile(tiao,8)')
        self.assertTrue(all(c['loss_pressure'] == 0 for c in result['analysis']['forced_discard_candidates']))

    def test_single_forced_tile_cannot_escape_to_other_suit(self):
        s = self.body['state']
        s['hand'] = [dict(t, suit=1) if t['suit'] == 2 and t['rank'] != 8 else t for t in s['hand']]
        result = C.decide_state(self.body)
        self.assertEqual(result['tile_label'], 'Tile(tiao,8)')

    def test_no_public_evidence_retains_deterministic_tiebreak(self):
        with patch.object(S, 'loss_pressure', return_value=({21: 0, 23: 0, 25: 0}, {})):
            self.assertEqual(C.decide_state(self.body)['tile_label'], 'Tile(tiao,8)')

    def test_low_threat_keeps_original_cleanup_order(self):
        with patch.object(S, 'loss_pressure', return_value=({21: .1, 23: .4, 25: .9}, {})):
            self.assertEqual(C.decide_state(self.body)['tile_label'], 'Tile(tiao,8)')

    def test_high_threat_public_melds_change_only_within_forced_suit(self):
        s = self.body['state']
        s.update(remaining_tiles=8, turn_counts={str(i): 12 for i in range(4)},
                 opponent_melds={'0': [{'type': 'peng', 'tiles': [{'suit': 2, 'rank': r}] * 3,
                                       'from_who': 2} for r in (1, 5, 9)]},
                 river=[{'suit': 2, 'rank': 4}], discards={'0': [{'suit': 2, 'rank': 4}]})
        result = C.decide_state(self.body)
        self.assertEqual(result['tile_label'], 'Tile(tiao,4)')
        self.assertTrue(result['analysis']['forced_discard_risk_first'])


if __name__ == '__main__':
    unittest.main()

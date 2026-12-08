import copy
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import chance_analysis as C
from decision_value import tile


def ready_case():
    hand = [0, 0, 0, 1, 2, 3, 4, 5, 6, 6, 7, 8, 10, 10]
    body = {'state': {'hand': [tile(c) for c in hand], 'melds': [],
            'river': [], 'my_index': 0, 'dingque_suit': 2,
            'remaining_tiles': 30, 'present_seats': [0, 1, 2, 3]}}
    response = {'action_type': 'discard', 'tile_label': 'Tile(tong,2)',
                'analysis': {'decision_candidates': [{'tile': 'Tile(tong,2)'},
                    {'tile': 'Tile(wan,1)'}, {'tile': 'Tile(wan,2)'}]}}
    return body, response


class ChanceAnalysisTests(unittest.TestCase):
    def test_hypergeometric_without_replacement(self):
        self.assertAlmostEqual(C.hit_chance(20, 3, 4),
                               1 - math.comb(17, 4) / math.comb(20, 4))
        self.assertEqual(C.hit_chance(10, 2, 0), 0)
        self.assertEqual(C.hit_chance(10, 0, 4), 0)
        self.assertEqual(C.hit_chance(3, 1, 3), 1)

    def test_discard_stays_visible_and_does_not_mutate(self):
        body, response = ready_case()
        original = copy.deepcopy((body, response))
        result = C.describe_chances(body, response)
        chosen = result['selected']
        self.assertEqual(chosen['shanten'], 0)
        self.assertEqual(chosen['unseen_pool'], 94)
        self.assertEqual(chosen['live_outs'], 2)
        self.assertEqual(chosen['draw_horizon'], 4)
        self.assertAlmostEqual(chosen['self_draw_chance'],
                               1 - math.comb(92, 4) / math.comb(94, 4))
        self.assertIsNone(chosen['improvement_chance'])
        self.assertEqual((body, response), original)
        self.assertEqual(result['alternative']['label'], 'Tile(wan,1)')
        self.assertIn('不含他人放炮', chosen['assumption'])

    def test_no_future_draws(self):
        body, response = ready_case()
        body['state']['remaining_tiles'] = 3
        result = C.describe_chances(body, response)['selected']
        self.assertEqual(result['draw_horizon'], 0)
        self.assertEqual(result['self_draw_chance'], 0)

    def test_unknown_wall_is_unknown(self):
        body, response = ready_case()
        del body['state']['remaining_tiles']
        result = C.describe_chances(body, response)['selected']
        self.assertIsNone(result['draw_horizon'])
        self.assertIsNone(result['self_draw_chance'])

    def test_invalid_wall_types_are_unknown(self):
        for remaining in (True, '30', 30.0):
            body, response = ready_case()
            body['state']['remaining_tiles'] = remaining
            self.assertIsNone(C.describe_chances(body, response)['selected']['draw_horizon'])

    def test_dead_wait(self):
        body, response = ready_case()
        body['state']['river'] = [tile(10), tile(10)]
        result = C.describe_chances(body, response)['selected']
        self.assertEqual(result['shanten'], 0)
        self.assertEqual(result['live_outs'], 0)
        self.assertEqual(result['self_draw_chance'], 0)

    def test_unready_only_reports_improvement(self):
        body, response = ready_case()
        body['state']['hand'][0] = tile(14)
        result = C.describe_chances(body, response)['selected']
        self.assertGreater(result['shanten'], 0)
        self.assertIsNone(result['self_draw_chance'])
        self.assertAlmostEqual(result['improvement_chance'],
                               result['live_outs'] / result['unseen_pool'])
        self.assertIn('进张', result['outs_kind'])
        body['state']['remaining_tiles'] = 0
        result = C.describe_chances(body, response)['selected']
        self.assertEqual(result['improvement_chance'], 0)
        del body['state']['remaining_tiles']
        result = C.describe_chances(body, response)['selected']
        self.assertIsNone(result['improvement_chance'])

    def test_alternative_respects_forced_missing_suit(self):
        body, response = ready_case()
        body['state']['hand'][-2:] = [tile(18), tile(19)]
        response['tile_label'] = 'Tile(tiao,1)'
        response['analysis']['decision_candidates'] = [
            {'tile': 'Tile(wan,1)'}, {'tile': 'Tile(tiao,2)'},
            {'tile': 'Tile(wan,2)'}]
        result = C.describe_chances(body, response)
        self.assertEqual(result['alternative']['label'], 'Tile(tiao,2)')

    def test_other_actions_and_invalid_discard_are_ignored(self):
        body, response = ready_case()
        self.assertEqual(C.describe_chances(body, dict(response, action_type='wait')), {})
        self.assertEqual(C.describe_chances(body, dict(response, tile_label='Tile(tiao,9)')), {})


if __name__ == '__main__':
    unittest.main()

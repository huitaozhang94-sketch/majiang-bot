"""Actual ready hands must compare lower-pressure one-shanten discards."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C


def case(index):
    return json.loads((ROOT/'tests/fixtures/ready_defense_last8.json').read_text(encoding='utf8'))[index]['body']


class ReadyDefenseLastEight(unittest.TestCase):
    def test_nonzero_risk_retreats_are_compared_but_live_ready_is_preserved(self):
        for index, expected in ((0, 'Tile(wan,3)'), (1, 'Tile(wan,3)'),
                                (3, 'Tile(tiao,9)')):
            with self.subTest(index=index):
                body = case(index); original = copy.deepcopy(body)
                result = C.decide_state(body)
                options = {o['tile']: o for o in result['analysis']['decision_candidates']}
                self.assertIn(expected, options)
                self.assertEqual(result['analysis']['shanten'], 0)
                retreat = options[expected]
                self.assertTrue(retreat['attack_lower_bound'])
                self.assertGreater(retreat['loss_pressure'], 0)
                self.assertFalse(result['analysis']['safe_retreat']['selected'])
                self.assertFalse(result['analysis']['defensive_escape'])
                self.assertIn('仍可能点炮', result['analysis']['explanation'])
                comparison = result['analysis']['ready_defense_comparison']
                self.assertLess(comparison['best_ready']['score'], comparison['best_retreat']['score'])
                self.assertTrue(comparison['ready_preserved'])
                self.assertIn('优先保听', result['analysis']['explanation'])
                self.assertEqual(body, original)

    def test_zero_risk_alternative_is_explicit_even_when_ready_is_selected(self):
        result = C.decide_state(case(2))
        comparison = result['analysis'].get('ready_defense_comparison')
        self.assertIsNotNone(comparison)
        self.assertTrue(comparison['considered'])
        self.assertEqual(comparison['best_retreat']['loss_pressure'], 0)
        self.assertIn('退听对比', result['analysis']['explanation'])

    def test_last_rotation_does_not_add_unmodelled_exhaustive_draw_exposure(self):
        body = case(3)
        body['state']['remaining_tiles'] = 3
        result = C.decide_state(body)
        self.assertEqual(result['analysis']['shanten'], 0)
        self.assertFalse(result['analysis'].get('ready_defense_comparison', {}).get('considered', False))

    def test_ranker_cannot_override_live_ready_preservation(self):
        from training.policy import new_residual_model, validate_model, model_fingerprint
        model = new_residual_model('unit-test')
        model['weights'] = [-100, 0, 0, 0, 0, 0, 0]
        model['fingerprint'] = model_fingerprint(model)
        validate_model(model)
        context = {'model': model, 'status': {'requested': True, 'used': False}}
        result = C._decide_state(case(3), context)
        self.assertEqual(result['analysis']['shanten'], 0)
        self.assertFalse(result['analysis']['ready_defense_comparison']['selected_retreat'])

    def test_ready_call_risk_bound_retains_previously_compared_retreat_explanation(self):
        from training.policy import new_residual_model, validate_model, model_fingerprint
        model = new_residual_model('unit-test')
        model.update(call_profile='ready_speed_v1', call_max_risk=.25)
        model['fingerprint'] = model_fingerprint(model)
        validate_model(model)
        result = C._decide_state(case(2), {'model': model,
                                         'status': {'requested': True, 'used': False}})
        self.assertEqual(result['analysis']['shanten'], 0)
        comparison = result['analysis']['ready_defense_comparison']
        self.assertTrue(comparison['considered'])
        self.assertEqual(comparison['best_retreat']['loss_pressure'], 0)


if __name__ == '__main__':
    unittest.main()

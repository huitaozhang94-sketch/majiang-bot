"""Public-state regression for the actual 19:05:01 ready-hand deal-in."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import advice_text as A


def actual_case():
    return json.loads((ROOT / 'tests/fixtures/evening_ready_defense.json').read_text(encoding='utf8'))


class EveningReadyDefense(unittest.TestCase):
    def test_ready_hand_does_not_keep_inferior_wait_due_to_stale_pair_bonus(self):
        body = json.loads((ROOT / 'tests/fixtures/evening_ready_pairs.json').read_text(encoding='utf8'))
        answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(tiao,2)')
        self.assertEqual(answer['analysis']['shanten'], 0)
        candidates = {o['tile']: o for o in answer['analysis']['decision_candidates']}
        self.assertGreater(candidates['Tile(tiao,2)']['score'], candidates['Tile(tiao,4)']['score'])
        self.assertEqual(sum(answer['analysis']['waits'].values()), 4)
        self.assertIn('value_model', answer['analysis'])

    def test_live_ready_survives_even_when_safe_retreat_scores_higher(self):
        body = actual_case()
        # The real own kong is concealed: corrected menqing doubles ready's
        # value. Disable the room's optional bonuses for the negative case.
        body['state']['room_options'] = {'byMenQingZhongZhang': 0}
        before = copy.deepcopy(body)
        answer = C.decide_state(body)
        self.assertEqual(answer['tile_label'], 'Tile(tong,2)')
        self.assertEqual(answer['analysis']['shanten'], 0)
        self.assertFalse(answer['analysis']['defensive_escape'])
        candidates = {o['tile']: o for o in answer['analysis']['decision_candidates']}
        self.assertIn('Tile(tong,2)', candidates)
        self.assertIn('Tile(tiao,7)', candidates)
        self.assertIn('Tile(tiao,9)', candidates)
        self.assertEqual(candidates['Tile(tiao,7)']['loss_pressure'], 0)
        self.assertTrue(candidates['Tile(tiao,7)']['attack_lower_bound'])
        self.assertEqual(body, before)
        explanation = answer['analysis']['explanation']
        self.assertIn('优先保听', explanation)
        self.assertNotIn('牌墙将尽', explanation)

    def test_real_concealed_kong_value_keeps_positive_ready_but_displays_safe_retreat(self):
        answer = C.decide_state(actual_case())
        self.assertEqual(answer['tile_label'], 'Tile(tong,2)')
        self.assertEqual(answer['analysis']['fan_potential'], 4)
        comparison = answer['analysis']['ready_defense_comparison']
        self.assertTrue(comparison['considered'])
        self.assertGreater(comparison['best_ready']['score'], 0)
        self.assertEqual(comparison['best_retreat']['loss_pressure'], 0)

    def test_without_public_kong_pressure_keeps_live_ready(self):
        body = actual_case()
        body['state']['opponent_melds']['3'] = []
        answer = C.decide_state(body)
        self.assertEqual(answer['analysis']['shanten'], 0)
        self.assertFalse(answer['analysis']['defensive_escape'])

    def test_unknown_lack_cannot_certify_safe_retreat(self):
        body = actual_case()
        del body['state']['dingque_suits']['3']
        answer = C.decide_state(body)
        self.assertFalse(answer['analysis'].get('safe_retreat', {}).get('considered', False))

    def test_still_active_other_suit_opponent_is_not_ignored(self):
        body = actual_case()
        body['state']['won_players'] = [2]
        answer = C.decide_state(body)
        self.assertFalse(answer['analysis'].get('safe_retreat', {}).get('considered', False))

    def test_partial_presence_list_cannot_hide_unwon_opponents(self):
        body = actual_case()
        body['state'].update(won_players=[], present_seats=[0, 3],
                             dingque_suits={'0': 0, '1': 0, '2': 1, '3': 2})
        answer = C.decide_state(body)
        self.assertFalse(answer['analysis']['safe_retreat']['considered'])

    def test_boolean_winner_flag_cannot_remove_a_different_lack_opponent(self):
        body = actual_case()
        body['state']['won_players'] = [True, 2]
        answer = C.decide_state(body)
        self.assertFalse(answer['analysis']['safe_retreat']['considered'])

    def test_last_rotation_keeps_ready_without_exhaustive_settlement_model(self):
        for remaining in (0, 1, 2, 3):
            body = actual_case()
            body['state']['remaining_tiles'] = remaining
            with self.subTest(remaining=remaining):
                answer = C.decide_state(body)
                self.assertFalse(answer['analysis'].get('safe_retreat', {}).get('considered', False))

    def test_one_public_kong_does_not_force_abandoning_ready(self):
        body = actual_case()
        # Reduce the actual two-kong public threat to one kong.
        body['state']['opponent_melds']['3'] = body['state']['opponent_melds']['3'][:1]
        answer = C.decide_state(body)
        self.assertEqual(answer['analysis']['shanten'], 0)

    def test_residual_ranker_cannot_break_profitable_ready_via_retreat_candidates(self):
        from training.policy import new_residual_model, validate_model, model_fingerprint
        body = actual_case()
        body['state']['opponent_melds']['3'] = body['state']['opponent_melds']['3'][:1]
        model = new_residual_model('unit-test')
        model['weights'] = [-100, 0, 0, 0, 0, 0, 0]
        model['fingerprint'] = model_fingerprint(model)
        validate_model(model)
        context = {'model': model, 'status': {'requested': True, 'used': False}}
        answer = C._decide_state(body, context)
        self.assertEqual(answer['analysis']['shanten'], 0)
        self.assertFalse(answer['analysis']['safe_retreat']['selected'])

    def test_explanation_never_calls_one_shanten_outs_winning_waits(self):
        response = {'action_type': 'discard', 'tile_label': 'Tile(tong,2)', 'analysis': {
            'shanten': 0, 'decision_candidates': [
                {'tile': 'Tile(tong,2)', 'shanten': 0, 'live_outs': 4},
                {'tile': 'Tile(tiao,9)', 'shanten': 1, 'live_outs': 22}]}}
        text = A.describe({'state': {}}, response)
        self.assertNotIn('可听22张', text)
        self.assertIn('1向听', text)


if __name__ == '__main__':
    unittest.main()

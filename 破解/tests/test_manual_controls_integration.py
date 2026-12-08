"""Server integration preserves legality while manual choices take priority."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C


def case(at):
    rows = json.loads((ROOT/'tests/fixtures/flush_2233.json').read_text(encoding='utf8'))
    return next(r['body'] for r in rows if r['ts'].endswith(at))


def plan(mode, suit=None):
    return dict(mode=mode, suit=suit, generation=3, scope_id='this-hand-only')


class ManualControlsIntegration(unittest.TestCase):
    def test_original_big_hand_controls_apply_to_the_complete_pipeline(self):
        actual = json.loads((ROOT/'tests/fixtures/big_hand_real.json').read_text(encoding='utf8'))['body']
        for level, penalty, draws, expected in [(0, 0, 8, 'Tile(wan,1)'),
                (1, 0, 8, 'Tile(wan,1)'), (2, 0, 8, 'Tile(tiao,1)'),
                (2, .5, 8, 'Tile(wan,1)'), (2, 0, 12, 'Tile(wan,1)')]:
            with self.subTest(level=level, penalty=penalty, draws=draws):
                body = copy.deepcopy(actual)
                body['big_hand'] = dict(level=level, step_penalty=penalty, min_draws=draws)
                reply = C.decide_state(body)
                self.assertEqual(reply['tile_label'], expected)
                self.assertIn('搏大牌', reply['analysis']['explanation'])

    def test_manual_plan_metadata_survives_big_hand_priority(self):
        body = case('22:34:00'); body['manual_plan'] = plan('flush', 2)
        body['big_hand'] = dict(level=2, step_penalty=0, min_draws=0)
        reply = C.decide_state(body)
        self.assertEqual(reply['analysis']['manual_plan']['status'], 'active')
        self.assertEqual(reply['analysis']['big_hand_policy']['reason_code'], 'manual_plan_priority')

    def test_actual_flush_follows_request_and_reports_identity(self):
        body = case('22:34:00'); body['manual_plan'] = plan('flush', 2)
        original = copy.deepcopy(body)
        reply = C.decide_state(body)
        self.assertEqual(reply['action_type'], 'discard')
        self.assertTrue(reply['tile_label'].startswith('Tile(wan,'))
        metadata = reply['analysis']['manual_plan']
        self.assertEqual(metadata['scope_id'], 'this-hand-only')
        self.assertEqual(metadata['generation'], 3)
        self.assertEqual(metadata['status'], 'active')
        self.assertIn('人工指定', reply['analysis']['explanation'])
        self.assertEqual(body, original)

    def test_seven_pairs_and_wait_inventory_describe_selected_discard(self):
        hand = C.E.parse_hand('1122334455万6678筒')
        body = {'state': {'hand': [C.V.tile(c) for c in hand], 'melds': [],
                         'dingque_suit': 2, 'my_index': 0, 'is_my_turn': True,
                         'remaining_tiles': 40}, 'available': ['discard'],
                'manual_plan': plan('seven_pairs')}
        reply = C.decide_state(body)
        self.assertIn(reply['tile_label'], ('Tile(tong,7)', 'Tile(tong,8)'))
        self.assertEqual(reply['analysis']['route'], 'QIDUI')
        self.assertEqual(reply['analysis']['wait_inventory']['total_unseen'], 3)
        self.assertIn('听口余张', reply['analysis']['explanation'])

    def test_blocked_target_remains_blocked_without_automatic_pass(self):
        body = case('22:34:00'); body['manual_plan'] = plan('flush', 1)
        reply = C.decide_state(body)
        self.assertEqual(reply['action_type'], 'wait')
        self.assertEqual(reply['analysis']['manual_plan']['status'], 'blocked')

    def test_human_win_is_proposal_with_values_and_inventory_not_automatic_pass(self):
        body = case('22:33:39'); body.update(manual_hu=True, manual_plan=plan('seven_pairs'))
        reply = C.decide_state(body)
        self.assertEqual(reply['action_type'], 'hu')
        self.assertEqual(reply['analysis']['manual_plan']['status'], 'blocked')
        self.assertTrue(reply['analysis']['wait_inventory']['current_win']['available_now'])
        self.assertIn('由你', reply['analysis']['explanation'])

    def test_explicit_plan_disables_learned_ranking(self):
        body = case('22:34:00'); body.update(manual_plan=plan('flush', 2), use_rl=True)
        context = {'model': {'decision_profile': 'win_safety_v1'},
                   'status': {'requested': True, 'used': False}}
        with patch.object(C.RL, 'resolve', return_value=context), \
                patch('training.policy.choose_action', side_effect=AssertionError('manual route owns this action')):
            reply = C.decide_state(body)
        self.assertEqual(reply['analysis']['rl']['state'], 'manual_plan')
        self.assertFalse(reply['analysis']['rl']['used'])


if __name__ == '__main__':
    unittest.main()

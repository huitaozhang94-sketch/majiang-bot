"""Visible live waits are separate from unknown wall copies and the current offer."""
import copy
import importlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C


def case(at):
    rows = json.loads((ROOT/'tests/fixtures/flush_2233.json').read_text(encoding='utf8'))
    return next(r['body'] for r in rows if r['ts'].endswith(at))


def describe(body, response=None):
    return importlib.import_module('wait_inventory').describe(
        body, C.decide_state(body) if response is None else response)


class WaitInventoryTests(unittest.TestCase):
    def test_explicit_offer_already_in_river_is_not_recounted_when_owner_is_ambiguous(self):
        seven = C.V.tile(6)
        body = {'state': {'hand': [C.V.tile(c) for c in C.E.parse_hand('1122334455667万')],
                'melds': [], 'my_index': 0, 'is_my_turn': False, 'dingque_suit': 2,
                'river': [seven, seven], 'discards': {'1': [seven], '2': [seven]},
                'pending_tile': seven}, 'available': ['hu', 'pass']}
        value = describe(body, {'action_type': 'hu', 'tile_label': 'Tile(wan,7)'})
        row = next(r for r in value['waits'] if r['tile'] == 'Tile(wan,7)')
        self.assertEqual(row['seen'], 3)
        self.assertEqual(row['unseen'], 1)

    def test_all_core_opening_menu_aliases_suppress_wait_inventory(self):
        for alias in ('pending_actions', 'pending', 'actions'):
            for stage in ('huanpai', 'dingque'):
                with self.subTest(alias=alias, stage=stage):
                    body = {'state': {'hand': [C.V.tile(c) for c in C.E.parse_hand('1122334455667万')],
                                      'my_index': 0, 'melds': [], 'is_my_turn': False,
                                      'remaining_tiles': 55, alias: [stage]}, 'available': []}
                    value = describe(body)
                    self.assertEqual(value['status'], 'unavailable')
                    self.assertEqual(value['waits'], [])

    def test_real_ready_discard_counts_unseen_not_exact_wall(self):
        body = case('22:33:35'); saved = copy.deepcopy(body)
        value = describe(body)
        rows = {r['tile']: r for r in value['waits']}
        self.assertEqual(value['total_unseen'], 4)
        self.assertEqual(rows['Tile(tong,8)']['unseen'], 2)
        self.assertEqual(rows['Tile(tong,9)']['unseen'], 2)
        self.assertEqual(rows['Tile(tong,9)']['wall_lower'], 0)
        self.assertEqual(rows['Tile(tong,9)']['wall_upper'], 2)
        self.assertIn('不等于牌墙', value['display_text'])
        self.assertEqual(body, saved)

    def test_dead_waits_are_visible_with_zero_copies(self):
        body = case('22:33:35')
        body['state']['river'].extend([C.V.tile(c) for c in (16, 16, 17, 17)])
        value = describe(body, {'action_type': 'discard', 'tile_label': 'Tile(wan,8)'})
        self.assertEqual(value['status'], 'dead')
        self.assertEqual(value['total_unseen'], 0)
        self.assertTrue(value['waits'])
        self.assertTrue(all(row['unseen'] == 0 for row in value['waits']))
        self.assertIn('无公开未见活口', value['display_text'])

    def test_current_fourth_visible_copy_still_wins(self):
        body = case('22:33:39')
        body['state']['river'].append(C.V.tile(17))
        value = describe(body, {'action_type': 'hu', 'tile_label': 'Tile(tong,9)'})
        self.assertTrue(value['current_win']['available_now'])
        row = next(row for row in value['waits'] if row['tile'] == 'Tile(tong,9)')
        self.assertEqual(row['unseen'], 0)
        self.assertIn('当前这张仍可胡', value['display_text'])

    def test_opponent_same_suit_evidence_is_qualified_not_subtracted_as_known_copies(self):
        body = case('22:33:35')
        body['state']['opponent_melds']['3'] = [
            {'type': 'peng', 'tiles': [C.V.tile(9)]*3},
            {'type': 'peng', 'tiles': [C.V.tile(10)]*3}]
        value = describe(body)
        row = next(row for row in value['waits'] if row['tile'] == 'Tile(tong,9)')
        self.assertEqual(row['unseen'], 2)
        holder = next(h for h in row['possible_holders'] if h['seat'] == 3)
        self.assertTrue(any('留用' in e or '副露' in e for e in holder['evidence']))

    def test_declared_lack_is_not_proof_of_no_hidden_copies(self):
        body = case('22:33:35')
        body['state']['dingque_suits']['1'] = 1
        value = describe(body)
        holder = next(h for h in value['waits'][0]['possible_holders'] if h['seat'] == 1)
        self.assertTrue(any('暂持' in e for e in holder['evidence']))

    def test_self_draw_reference_is_labelled_as_conditional(self):
        value = describe(case('22:35:19'))
        self.assertTrue(value['current_win']['available_now'])
        self.assertEqual(value['reference'], 'discard_current_draw_reference')
        self.assertIn('打回摸入张', value['display_text'])

    def test_terminal_and_opening_do_not_display_old_waits(self):
        body = case('22:33:35'); body['state']['game_over'] = True
        self.assertEqual(describe(body, {'action_type': 'wait'})['status'], 'unavailable')
        body = case('22:33:35'); body['available'] = ['huanpai']
        self.assertEqual(describe(body, {'action_type': 'huanpai'})['status'], 'unavailable')

    def test_confirmed_lack_map_fallback_does_not_publish_illegal_waits(self):
        body = case('22:33:35')
        body['state']['dingque_suit'] = None
        body['state']['dingque_suits'][str(body['state']['my_index'])] = 1
        value = describe(body, {'action_type': 'discard', 'tile_label': 'Tile(wan,8)'})
        self.assertEqual(value['status'], 'not_ready')
        self.assertEqual(value['waits'], [])

    def test_explicit_current_offer_missing_from_river_consumes_one_copy(self):
        body = case('22:33:39'); state = body['state']
        state['pending_tile'] = C.V.tile(17)
        state['river'] = [t for t in state['river'] if C.tile_to_engine(t) != 17]
        state['discards'] = {s: [t for t in ts if C.tile_to_engine(t) != 17]
                             for s, ts in state['discards'].items()}
        value = describe(body, {'action_type': 'hu', 'tile_label': 'Tile(tong,9)'})
        row = next(row for row in value['waits'] if row['tile'] == 'Tile(tong,9)')
        self.assertEqual(row['seen'], 3)  # own two + the explicit current offer
        self.assertEqual(row['unseen'], 1)


if __name__ == '__main__':
    unittest.main()

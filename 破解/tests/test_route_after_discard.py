"""Action explanations must describe the hand the chosen discard leaves."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decision_value as V
import mj_engine as E
import route as R
from tile_state import tile_code


def recorded(folder, row):
    name = 'decisions.jsonl' if folder == '20261113-live-0108' else 'decide_20261113.jsonl'
    return json.loads((ROOT / 'diagnostics' / folder / name).read_text(encoding='utf8').splitlines()[row - 1])['body']['state']


def state(text, **extra):
    return dict(hand=[V.tile(c) for c in E.parse_hand(text)], my_index=0,
                dingque_suit=2, melds=[], river=[], **extra)


class RouteAfterDiscard(unittest.TestCase):
    def plan(self, s, discard, **extra):
        hand = [tile_code(t) for t in s['hand']]
        after = hand.copy(); after.remove(discard)
        value = V.summary(after, len(s.get('melds') or []), s, V.inventory(hand, s))
        fn = getattr(R, 'plan_after_discard', None)
        self.assertIsNotNone(fn, 'the final action must have its own route explanation')
        return fn(s, after, value, **extra)

    def test_real_broken_pair_normal_wait_does_not_claim_seven_pairs(self):
        s = recorded('20261113-live-0108', 24)
        p = self.plan(s, 0)
        self.assertEqual((p['route'], p['target_fan'], p['main_suit']), ('FAST', 1, None))
        self.assertEqual(p['discard_first'], [])
        self.assertNotIn('七对', json.dumps(p['milestones'], ensure_ascii=False))

    def test_real_ready_exit_clears_old_qingdui_target_and_milestones(self):
        p = self.plan(recorded('20261113-live-0108', 49), 22)
        self.assertEqual((p['route'], p['target_fan']), ('FAST', 1))
        self.assertNotIn('清对', json.dumps(p, ensure_ascii=False))

    def test_real_seven_pair_waits_keep_their_actual_route(self):
        for row in (76, 79):
            with self.subTest(row=row):
                p = self.plan(recorded('20261113_qidui_review', row), 14)
                self.assertEqual((p['route'], p['target_fan']), ('QIDUI', 4))
                self.assertEqual(p['discard_first'], [])

    def test_certified_flush_target_rebuilds_keep_and_clear_side_tile_plan(self):
        p = self.plan(recorded('20261113-live-0108', 24), 18, flush_target=0)
        self.assertEqual((p['route'], p['target_fan'], p['main_suit']), ('FLUSH', 4, 0))
        self.assertEqual(p['discard_first'], ['3条'])
        self.assertTrue(all(t.endswith('万') for t in p['keep']))
        self.assertIn('清七对', p['reason'])

    def test_pure_live_wait_and_pure_seven_pairs_have_distinct_routes(self):
        for text, expected, target in [('12345678911123万', 'FLUSH', 4),
                                       ('11223344556679万', 'QIDUI', 16)]:
            with self.subTest(text=text):
                p = self.plan(state(text), E.parse_hand(text)[-1])
                self.assertEqual((p['route'], p['target_fan'], p['main_suit']), (expected, target, 0))

    def test_off_suit_meld_forbids_pure_flush_description(self):
        s = state('12345678912万')
        s['melds'] = [{'type': 'peng', 'tiles': [V.tile(9)] * 3}]
        p = self.plan(s, 1)
        self.assertEqual((p['route'], p['main_suit']), ('FAST', None))

    def test_unknown_meld_cannot_prove_a_flush(self):
        s = state('12345678912万')
        s['melds'] = [{'type': 'peng', 'tiles': []}]
        p = self.plan(s, 1)
        self.assertEqual((p['route'], p['main_suit']), ('FAST', None))

    def test_discarded_fourth_copy_does_not_reappear_as_seven_pair_wait(self):
        # Four 1s are known before discarding one. The resulting six pairs
        # cannot wait on the discarded fourth 1 as if it returned to the pool.
        s = state('11112233445566万')
        p = self.plan(s, 0)
        self.assertNotEqual(p['route'], 'QIDUI')

    def test_unready_replanning_keeps_discarded_copy_visible(self):
        s = state('11112233445579万')
        s['river'] = [V.tile(6)] * 3 + [V.tile(8)] * 3
        p = self.plan(s, 0)
        self.assertNotEqual(p['route'], 'QIDUI')

    def test_defensive_escape_replaces_attack_plan_and_has_no_safe_guarantee(self):
        p = self.plan(recorded('20261113-live-0108', 24), 18, defensive_escape=True)
        self.assertEqual((p['route'], p['target_fan'], p['main_suit']), ('DEFENSE', 0, None))
        self.assertEqual(p['keep'], [])
        self.assertNotIn('100%', json.dumps(p, ensure_ascii=False))

    def test_projection_does_not_mutate_request(self):
        s = recorded('20261113-live-0108', 24); original = copy.deepcopy(s)
        self.plan(s, 18, flush_target=0)
        self.assertEqual(s, original)


if __name__ == '__main__':
    unittest.main()

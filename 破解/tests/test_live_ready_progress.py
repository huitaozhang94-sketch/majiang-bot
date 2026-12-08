"""Do not count a draw that only reaches a physically impossible ready hand."""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import decision_value as V


def fixture(index):
    return json.loads((ROOT/'tests/fixtures/gang_dead_progress.json').read_text(encoding='utf8'))[index]['body']


class LiveReadyProgress(unittest.TestCase):
    def rest(self, body, label):
        hand = C.hand_from_state(body['state'])
        hand.remove(next(c for c in set(hand) if C.label_of(c) == label))
        return hand

    def test_real_four_progress_copies_only_lead_to_dead_five_tong_wait(self):
        body = fixture(0); state = body['state']; saved = copy.deepcopy(state)
        hand = self.rest(body, 'Tile(wan,2)'); visible = C.visible_counts(state)
        self.assertEqual(C.E.ukeire(hand, 2, visible=visible), 4)
        self.assertEqual(V.summary(hand, 2, state, visible)['ukeire'], 0)
        self.assertEqual(state, saved)

    def test_real_seventeen_progress_copies_exclude_dead_kong_tile_paths(self):
        body = fixture(1); state = body['state']
        hand = self.rest(body, 'Tile(tong,8)'); visible = C.visible_counts(state)
        self.assertEqual(C.E.ukeire(hand, 2, visible=visible), 17)
        self.assertEqual(V.summary(hand, 2, state, visible)['ukeire'], 12)

    def test_wire_discard_candidates_do_not_publish_dead_progress_as_live(self):
        result = C.decide_state(fixture(1))
        options = {o['tile']: o for o in result['analysis']['decision_candidates']}
        self.assertEqual(options['Tile(tong,8)']['live_outs'], 12)
        chances = result['analysis']['chance_analysis']
        for chance in (chances['selected'], chances['alternative']):
            self.assertEqual(chance['live_outs'], options[chance['label']]['live_outs'])
        # The correction may change the preferred discard; still verify the
        # originally suggested 8tong's displayed count is filtered too.
        import chance_analysis as CH
        prior = CH.describe_chances(fixture(1), {'action_type': 'discard',
                                              'tile_label': 'Tile(tong,8)'})
        self.assertEqual(prior['selected']['live_outs'], 12)
        self.assertIn('进入合法活听', result['analysis']['explanation'])

    def test_ready_waits_exclude_a_tile_already_in_own_kong(self):
        body = fixture(1); s = body['state']; h = self.rest(body, 'Tile(tong,8)')
        # This hypothetical draw/discard makes 68wan, but all 7wan are melded.
        h.append(5); h.remove(12)
        self.assertIn(6, C.E.ting_list(h, 2))
        self.assertEqual(C.visible_counts(s)[6], 4)
        self.assertNotIn(6, V.live_waits(h, 2, s, C.visible_counts(s)))

    def test_drawn_last_copy_is_consumed_before_counting_future_waits(self):
        h = C.E.parse_hand('123456789万1149筒')
        state = {'hand': [V.tile(c) for c in h], 'melds': [], 'dingque_suit': 2}
        visible = {c: 4 for c in range(27)}; visible[12] = 3
        self.assertEqual(C.E.xiangting(h, 0), 1)
        self.assertEqual(C.E.ukeire(h, 0, visible=visible), 1)
        self.assertEqual(V.live_ukeire(h, 0, state, visible), 0)

    def test_ready_destination_must_obey_forced_lack_discard(self):
        h = C.E.parse_hand('123456789万1149筒')
        state = {'hand': [V.tile(c) for c in h], 'melds': [], 'dingque_suit': 1}
        self.assertGreater(C.E.ukeire(h, 0), 0)
        self.assertEqual(V.live_ukeire(h, 0, state), 0)

    def test_other_live_destinations_remain_positive(self):
        h = C.E.parse_hand('123456789万1149筒')
        state = {'hand': [V.tile(c) for c in h], 'melds': [], 'dingque_suit': 2}
        self.assertGreater(V.live_ukeire(h, 0, state), 0)

    def test_pung_clearing_last_lack_tile_cannot_claim_dead_progress(self):
        state = copy.deepcopy(fixture(0)['state'])
        target = self.rest(fixture(0), 'Tile(wan,2)')
        state['melds'] = [m for m in state['melds']
                          if not all(C.tile_to_engine(t) == 8 for t in m['tiles'])]
        hand = target + [8, 8, 18]
        state.update(hand=[V.tile(c) for c in hand], pending_tile=V.tile(8),
                     is_my_turn=False)
        state['river'].append(V.tile(8))
        after, future = V.pung_state(hand, 8, state)
        after.remove(18)  # The mandatory discard clears the last lack tile.
        visible = C.visible_counts(state)
        self.assertEqual(V.summary(after, 2, future, visible)['ukeire'], 0)
        self.assertEqual(C._pung_progress(after, 2, future, visible)['ukeire'], 0)
        result = C._try_peng(hand, 1, ['peng'], 8, state,
                             offer_source='river+opponent_discard')
        self.assertEqual(result['action_type'], 'guo')


if __name__ == '__main__':
    unittest.main()

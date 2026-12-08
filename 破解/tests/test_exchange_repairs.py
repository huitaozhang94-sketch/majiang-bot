import collections
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'srv'))
import decider as C
import mj_engine as E


class ExchangeRepairs(unittest.TestCase):
    def test_real_round_keeps_open_34_instead_of_closed_13(self):
        record = json.loads((ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl').read_text(encoding='utf8').splitlines()[0])
        body = record['body']
        before = copy.deepcopy(body)
        result = C.decide_state(body)
        self.assertCountEqual(result['huanpai_tiles'], [C.label_of(c) for c in E.parse_hand('169万')])
        self.assertEqual(body, before)

    def test_isolated_middle_tile_is_kept_over_terminal_when_structure_ties(self):
        # 9筒 supports the same existing flush route. All four side tiles are singles.
        hand = E.parse_hand('1589万112233456筒')
        result = C.decide_huanpai(hand)
        self.assertCountEqual(result['huanpai_tiles'], [C.label_of(c) for c in E.parse_hand('189万')])

    def test_complete_sequence_kept_when_three_disconnected_tiles_can_be_sent(self):
        hand = E.parse_hand('145699万1112233筒')
        result = C.decide_huanpai(hand)
        self.assertCountEqual(result['huanpai_tiles'], [C.label_of(c) for c in E.parse_hand('199万')])

    def test_middle_tiles_can_be_sent_when_only_three_side_tiles_exist(self):
        hand = E.parse_hand('456万1122334456筒')
        result = C.decide_huanpai(hand)
        self.assertCountEqual(result['huanpai_tiles'], [C.label_of(c) for c in E.parse_hand('456万')])

    def test_incomplete_snapshot_does_not_exchange_mixed_suits(self):
        result = C.decide_huanpai(E.parse_hand('12万34筒56条'))
        self.assertEqual(result['action_type'], 'wait')

    def test_archived_exchanges_use_exactly_three_owned_same_suit_tiles(self):
        for filename in (ROOT / 'srv/decide_log/decide_20261112.jsonl',
                         ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl'):
            for line in filename.read_text(encoding='utf8').splitlines():
                b = json.loads(line)['body']
                if 'huanpai' not in b.get('available', []):
                    continue
                hand = C.hand_from_state(b['state'])
                result = C.decide_huanpai(hand, b['state'])
                if len(hand) not in (13, 14):
                    self.assertEqual(result['action_type'], 'wait')
                    continue
                selected = result['huanpai_tiles']
                have = collections.Counter(C.label_of(c) for c in hand)
                self.assertEqual(len(selected), 3)
                self.assertEqual(len({label.split(',')[0] for label in selected}), 1)
                self.assertFalse(collections.Counter(selected) - have)


if __name__ == '__main__':
    unittest.main()

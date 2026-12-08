"""Exchange suit-cost regression; production by default, explicit staged opt-in."""
import copy
import importlib.util
import itertools
import json
import os
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
STAGE=ROOT/'diagnostics/20261113-live-2018'
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
TARGET=Path(os.environ.get('EXCHANGE_SUIT_COST_TARGET',str(ROOT/'srv/decider.py')))
spec=importlib.util.spec_from_file_location('exchange_cost_target_decider',TARGET)
C=importlib.util.module_from_spec(spec);spec.loader.exec_module(C)


class ExchangeSuitCost(unittest.TestCase):
    def test_live_201754_clears_weak_three_tile_suit_and_retains_pair(self):
        fixture=json.loads((STAGE/'exchange_201754_fixture.json').read_text(encoding='utf8'))
        body=fixture['record']['body'];before=copy.deepcopy(body)
        result=C.decide_state(body)
        self.assertEqual(result['action_type'],'huanpai')
        self.assertCountEqual(result['huanpai_tiles'],fixture['expected_exchange'])
        self.assertIn('张数',result['analysis']['explanation'])
        self.assertEqual(body,before)

    def test_short_good_shapes_are_not_forced_out_by_tile_count(self):
        for short in ('123','111','117'):
            with self.subTest(shape=short):
                result=C.decide_huanpai(C.E.parse_hand(short+'万1479筒112233条'))
                self.assertTrue(all(x.startswith('Tile(tong,') for x in result['huanpai_tiles']))

    def test_live_shape_fix_is_suit_symmetric(self):
        hand=C.E.parse_hand('12269万113779筒289条')
        for permutation in itertools.permutations(range(3)):
            with self.subTest(suit_permutation=permutation):
                rotated=[permutation[c//9]*9+c%9 for c in hand]
                result=C.decide_huanpai(rotated)
                expected=[C.label_of(permutation[2]*9+r-1) for r in (2,8,9)]
                self.assertCountEqual(result['huanpai_tiles'],expected)

    def test_evening_round1_retains_two_pairs_and_does_not_worsen_remaining_structure(self):
        fixture=json.loads((STAGE/'exchange_184936_fixture.json').read_text(encoding='utf8'))
        body=fixture['record']['body']
        result=C.decide_huanpai(C.hand_from_state(body['state']),body['state'])
        # The old 4条+99条 split 44条. At equal retained shanten, 3条+99条
        # now preserves a third pair, as required by the pair-protection fix.
        self.assertCountEqual(result['huanpai_tiles'],['Tile(tiao,3)','Tile(tiao,9)','Tile(tiao,9)'])
        self.assertEqual(result['exchange_pairs']['split_pairs'],0)
        self.assertEqual(result['exchange_pairs']['kept_pairs'],3)
        self.assertIn('保留结构保护',result['reason'])

    def test_flush_exception_keeps_dominant_suit_even_with_complete_short_run(self):
        result=C.decide_huanpai(C.E.parse_hand('456万1122334456筒'))
        self.assertCountEqual(result['huanpai_tiles'],['Tile(wan,4)','Tile(wan,5)','Tile(wan,6)'])

    def test_within_suit_middle_tile_and_open_shape_repairs_survive(self):
        for hand,expected in (('1589万112233456筒','189万'),('145699万1112233筒','199万')):
            with self.subTest(hand=hand):
                result=C.decide_huanpai(C.E.parse_hand(hand))
                self.assertCountEqual(result['huanpai_tiles'],[C.label_of(c) for c in C.E.parse_hand(expected)])


if __name__=='__main__':unittest.main()

import importlib.util
from pathlib import Path
import random
import unittest


class SuitShantenPrototypeTests(unittest.TestCase):
    def prototype(self):
        path=Path(__file__).resolve().parents[1]/'diagnostics/20261113-goal90/suit_shanten_prototype.py'
        spec=importlib.util.spec_from_file_location('suit_shanten_prototype',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        return module

    def test_legal_shapes_honors_seven_pairs_quads_and_open_melds(self):
        fast=self.prototype()
        from engine.mj_engine import xiangting
        cases=[([0,1,2,3,4,5,9,10,11,18,19,20,8,8],0),
            ([0]*4+[1]*2+[2]*2+[10]*2+[18]*2+[26]*2,0),
            ([27]*3+[28]*3+[29]*3+[30]*3+[31]*2,0),
            ([0,0,1,2,7,8,9,9,11,12,17,18,26],0),
            ([0,0,1,2,7,8,9,9,11,12],1),
            ([0,1,2,9,9,18,19],2),([0,0,8,8],3),([0,0],4),([0],4)]
        for hand,meld in cases:
            with self.subTest(hand=hand,meld=meld):self.assertEqual(fast.xiangting(hand,meld),xiangting(hand,meld))

    def test_seeded_legal_concealed_hands_match_reference(self):
        fast=self.prototype()
        from engine.mj_engine import xiangting
        rng=random.Random(81375);wall=[i for i in range(34) for _ in range(4)]
        for meld in range(5):
            for size in (13-3*meld,14-3*meld):
                for _ in range(24):
                    hand=rng.sample(wall,size)
                    with self.subTest(hand=hand,meld=meld):self.assertEqual(fast.xiangting(hand,meld),xiangting(hand,meld))

    def test_numbered_suit_permutation_and_input_immutability(self):
        fast=self.prototype();hand=[0,0,1,2,7,8,9,9,10,11,18,19,20,26];before=hand[:]
        x=fast.xiangting(hand,0)
        self.assertEqual(fast.xiangting([(t+9)%27 for t in hand],0),x)
        self.assertEqual(hand,before)


if __name__=='__main__':unittest.main()

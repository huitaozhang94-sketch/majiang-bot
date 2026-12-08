import random
import unittest


class FastShantenTests(unittest.TestCase):
    def test_exact_reference_with_dense_honor_and_open_hands(self):
        from training import fast_shanten as F
        from engine import mj_engine as E
        rng=random.Random(61744)
        for mk in range(5):
            for types in (9,18,34):
                for extra in (0,1):
                    for _ in range(8):
                        hand=rng.sample([t for t in range(types) for _ in range(4)],13-3*mk+extra)
                        with self.subTest(melds=mk,hand=hand):self.assertEqual(F.xiangting(hand,mk),E.xiangting(hand,mk))

    def test_both_engine_aliases_use_acceleration_and_restore_after_error(self):
        from training import fast_shanten as F
        from engine import mj_engine as E
        from unittest.mock import patch
        original=E._xiangting_cached;teacher=None
        try:
            with F.offline_acceleration():
                from srv import decider as C
                teacher=C.E
                self.assertIs(E._xiangting_cached,F._xiangting_cached)
                self.assertIs(C.E._xiangting_cached,F._xiangting_cached)
                with patch.object(E,'_best_score',side_effect=AssertionError('slow path')):
                    self.assertIsInstance(E.xiangting([0,1,2,4,5,8,9,10,11,13,14,17,17]),int)
                raise RuntimeError('restore sentinel')
        except RuntimeError as exc:self.assertEqual(str(exc),'restore sentinel')
        self.assertIs(E._xiangting_cached,original)
        self.assertIsNot(teacher._xiangting_cached,F._xiangting_cached)


if __name__=='__main__':unittest.main()

import importlib
import importlib.util
import random
import sys
import types
import unittest


class FastWaitsTests(unittest.TestCase):
    def helper(self):
        self.assertIsNotNone(importlib.util.find_spec('training.fast_waits'),
                             'the opt-in offline cache helper is not implemented')
        return importlib.import_module('training.fast_waits')

    def engines(self):
        from engine import mj_engine as E
        from training.fast_shanten import offline_acceleration
        with offline_acceleration():
            from srv import decider
        return list({id(m):m for m in (E,decider.E)}.values())

    def test_import_is_inert_and_both_known_engine_aliases_restore(self):
        engines=self.engines();before=[(m,m.is_hu,m.waits_by_discard) for m in engines]
        F=self.helper()
        for m,hu,waits in before:
            self.assertIs(m.is_hu,hu);self.assertIs(m.waits_by_discard,waits)
        with F.offline_cache() as cache:
            self.assertTrue(cache.cache_info()['active'])
            for m,hu,waits in before:
                self.assertIsNot(m.is_hu,hu);self.assertIsNot(m.waits_by_discard,waits)
        self.assertFalse(cache.cache_info()['active'])
        for m,hu,waits in before:
            self.assertIs(m.is_hu,hu);self.assertIs(m.waits_by_discard,waits)

    def test_random_physical_hands_and_all_meld_counts_match_reference(self):
        F=self.helper();engines=self.engines();E=engines[0]
        rng=random.Random(81471);cases=[]
        for meld in range(5):
            for types_count in (9,18,27,34):
                for total in (13,14):
                    for _ in range(6):
                        hand=rng.sample([t for t in range(types_count) for _ in range(4)],total-3*meld)
                        cases.append((hand,meld,E.is_hu(hand,meld),E.waits_by_discard(hand,meld)))
        with F.offline_cache():
            for hand,meld,hu,waits in cases:
                for m in engines:
                    with self.subTest(hand=hand,meld=meld,engine=m.__name__):
                        self.assertEqual(m.is_hu(hand,meld),hu)
                        self.assertEqual(m.waits_by_discard(hand,meld),waits)
                        self.assertEqual(m.waits_by_discard(list(reversed(hand)),meld),waits)

    def test_seven_pairs_quads_honors_and_open_boundaries_match(self):
        F=self.helper();E=self.engines()[0]
        complete=[0,1,2,3,4,5,9,10,11,18,19,20,26,26]
        cases=[(complete[3*m:],m) for m in range(5)]
        cases += [([0]*4+[1]*4+[9]*2+[10]*2+[27]*2,0),
                  ([0]*3+[9]*3+[18]*3+[27]*3+[33]*2,0),
                  ([0]*4+[1,2,3]+[9,10,11]+[26]*4,0)]
        expected=[]
        for hand,meld in cases:
            for value in (hand,hand[:-1]):
                expected.append((value,meld,E.is_hu(value,meld),E.waits_by_discard(value,meld)))
        with F.offline_cache():
            for hand,meld,hu,waits in expected:
                with self.subTest(hand=hand,meld=meld):
                    self.assertEqual(E.is_hu(hand,meld),hu)
                    self.assertEqual(E.waits_by_discard(hand,meld),waits)

    def test_waits_returns_fresh_dict_and_fresh_lists_on_hits_and_misses(self):
        F=self.helper();E=self.engines()[0]
        hand=[0,1,2,3,4,5,9,10,11,18,19,20,26]
        expected=E.waits_by_discard(hand)
        self.assertTrue(expected)
        with F.offline_cache() as cache:
            first=E.waits_by_discard(hand)
            first[-1].append(999);first[99]=[999]
            second=E.waits_by_discard(list(reversed(hand)))
            self.assertEqual(second,expected)
            second[-1].clear()
            self.assertEqual(E.waits_by_discard(hand),expected)
            row=cache.cache_info()['engines'][E.__name__]['waits_by_discard']
            self.assertEqual(row['misses'],1);self.assertEqual(row['hits'],2)

    def test_cache_uses_a_snapshot_of_mutable_hand(self):
        F=self.helper();E=self.engines()[0]
        hand=[0,1,2,3,4,5,9,10,11,18,19,20,26,26]
        original=list(hand);expected=E.is_hu(hand)
        with F.offline_cache():
            self.assertEqual(E.is_hu(hand),expected)
            hand[-1]=25
            self.assertFalse(E.is_hu(hand))
            self.assertEqual(E.is_hu(original),expected)

    def test_limits_bound_each_engine_lru_and_real_calls_hit(self):
        F=self.helper();engines=self.engines()
        with F.offline_cache(hu_maxsize=4,waits_maxsize=2) as cache:
            for shift in range(15):
                hand=[(x+shift)%34 for x in [0,1,2,3,4,5,9,10,11,18,19,20,26,26]]
                for m in engines:
                    m.is_hu(hand);m.is_hu(list(reversed(hand)))
                    m.waits_by_discard(hand);m.waits_by_discard(list(reversed(hand)))
            for row in cache.cache_info()['engines'].values():
                self.assertLessEqual(row['is_hu']['currsize'],4)
                self.assertLessEqual(row['waits_by_discard']['currsize'],2)
                self.assertEqual(row['is_hu']['maxsize'],4)
                self.assertEqual(row['waits_by_discard']['maxsize'],2)
                self.assertGreater(row['is_hu']['hits'],0)
                self.assertGreater(row['waits_by_discard']['hits'],0)

    def test_noncacheable_inputs_keep_reference_values_and_exceptions(self):
        F=self.helper();E=self.engines()[0]
        class HandList(list):pass
        physical=[0,1,2,3,4,5,9,10,11,18,19,20,26]
        calls=[lambda f:f(tuple(physical)),lambda f:f(HandList(physical)),
            lambda f:f(iter(physical)),lambda f:f([0]*5+[1]*3+[2]*3+[3]*3),
            lambda f:f([-1]+physical),lambda f:f([34]+physical),
            lambda f:f([True]+physical),lambda f:f(['x']+physical),
            lambda f:f([0]*13,True),lambda f:f([0]*13,1.0),
            lambda f:f([0]*13,-1),lambda f:f([],5),lambda f:f(None),
            lambda f:f(),lambda f:f(physical,0,1),
            lambda f:f(physical,hand=physical),lambda f:f(physical,wall=[])]
        def outcome(fn,call):
            try:return ('value',call(fn))
            except Exception as exc:return ('error',type(exc),str(exc))
        for name in ('is_hu','waits_by_discard'):
            expected=[outcome(getattr(E,name),call) for call in calls]
            with F.offline_cache():
                for call,value in zip(calls,expected):
                    with self.subTest(function=name,expected=value):
                        self.assertEqual(outcome(getattr(E,name),call),value)

    def test_only_legal_list_keys_are_cached_and_keywords_work(self):
        F=self.helper();E=self.engines()[0]
        hand=[0,1,2,3,4,5,9,10,11,18,19,20,26,26]
        with F.offline_cache() as cache:
            self.assertTrue(E.is_hu(hand=hand,meld_k=0))
            self.assertTrue(E.is_hu(hand,0))
            before=cache.cache_info()['engines'][E.__name__]['is_hu'].copy()
            E.is_hu(tuple(hand));E.is_hu([0]*5+[1]*3+[2]*3+[3]*3)
            after=cache.cache_info()['engines'][E.__name__]['is_hu']
            self.assertEqual(before,after)

    def test_nested_exception_restores_outer_wrappers_then_exact_originals(self):
        F=self.helper();engines=self.engines()
        before=[(m,m.is_hu,m.waits_by_discard) for m in engines]
        with F.offline_cache() as outer:
            wrappers=[(m,m.is_hu,m.waits_by_discard) for m in engines]
            with self.assertRaisesRegex(RuntimeError,'sentinel'):
                with F.offline_cache(hu_maxsize=3,waits_maxsize=2) as inner:
                    raise RuntimeError('sentinel')
            self.assertFalse(inner.cache_info()['active'])
            self.assertTrue(outer.cache_info()['active'])
            for m,hu,waits in wrappers:
                self.assertIs(m.is_hu,hu);self.assertIs(m.waits_by_discard,waits)
        for m,hu,waits in before:
            self.assertIs(m.is_hu,hu);self.assertIs(m.waits_by_discard,waits)

    def test_environment_direct_alias_is_explicit_and_restores_on_exception(self):
        F=self.helper();self.engines()
        from training import environment
        from engine import mj_engine as E
        original=environment.is_hu
        with F.offline_cache():self.assertIs(environment.is_hu,original)
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with F.offline_cache(patch_environment=True) as cache:
                self.assertIs(environment.is_hu,E.is_hu)
                self.assertTrue(cache.cache_info()['environment_alias_patched'])
                raise RuntimeError('sentinel')
        self.assertIs(environment.is_hu,original)

    def test_unknown_modules_are_not_scanned_or_patched(self):
        F=self.helper();E=self.engines()[0]
        module=types.ModuleType('_fast_waits_unknown_alias_test');module.is_hu=E.is_hu
        sys.modules[module.__name__]=module
        original=module.is_hu
        try:
            with F.offline_cache(patch_environment=True):self.assertIs(module.is_hu,original)
        finally:sys.modules.pop(module.__name__)

    def test_composes_with_existing_shanten_context_in_both_orders(self):
        F=self.helper();engines=self.engines()
        from training import fast_shanten as S
        before=[(m,m.is_hu,m.waits_by_discard,m._xiangting_cached) for m in engines]
        hand=[0,1,2,3,4,5,9,10,11,18,19,20,26]
        expected=engines[0].waits_by_discard(hand)
        with S.offline_acceleration():
            with F.offline_cache():
                self.assertEqual(engines[0].waits_by_discard(hand),expected)
        with F.offline_cache():
            with S.offline_acceleration():
                self.assertEqual(engines[0].waits_by_discard(hand),expected)
        for m,hu,waits,shanten in before:
            self.assertIs(m.is_hu,hu);self.assertIs(m.waits_by_discard,waits)
            self.assertIs(m._xiangting_cached,shanten)

    def test_invalid_configuration_fails_before_alias_mutation(self):
        F=self.helper();engines=self.engines()
        before=[(m,m.is_hu,m.waits_by_discard) for m in engines]
        for config in ({'hu_maxsize':0},{'waits_maxsize':-1},{'hu_maxsize':True},
                       {'waits_maxsize':1.2},{'patch_environment':1}):
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    with F.offline_cache(**config):pass
        for m,hu,waits in before:
            self.assertIs(m.is_hu,hu);self.assertIs(m.waits_by_discard,waits)


if __name__=='__main__':unittest.main()

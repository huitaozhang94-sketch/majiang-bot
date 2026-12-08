"""Production uses the exact shared suit solver, without a temporary patch."""
import importlib.util
from pathlib import Path
import random
import sys
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import pytest
from engine import mj_engine as E


def reference():
    p=Path(__file__).resolve().parents[1]/'diagnostics/20261117-profit-integration/baseline-source/engine/mj_engine.py'
    spec=importlib.util.spec_from_file_location('production_shanten_old_reference',p)
    m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m);return m


def test_default_online_shanten_no_longer_uses_whole_hand_recursive_search():
    E._xiangting_cached.cache_clear()
    hand=E.parse_hand('22345689万23455筒')
    with patch.object(E,'_best_score',side_effect=AssertionError('whole-hand slow path')):
        assert isinstance(E.xiangting(hand),int)


def test_exact_across_honors_open_melds_and_dense_two_suit_hands():
    old=reference();rng=random.Random(771117)
    for mk in range(5):
        for kinds in (9,18,27,34):
            for extra in (0,1):
                for _ in range(20):
                    h=rng.sample([i for i in range(kinds) for _ in range(4)],13-3*mk+extra);before=list(h)
                    assert E.xiangting(h,mk)==old.xiangting(h,mk)
                    assert h==before


def test_parallel_requests_share_only_immutable_cache_results():
    hands=[E.parse_hand(s) for s in ('22345689万23455筒','11123456万345678筒','11223344万556677筒')]
    old=reference();expected=[old.xiangting(h) for h in hands]*12
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(E.xiangting,hands*12))==expected


def test_noninteger_internal_counts_keep_legacy_fallback():
    counts = (0.5,) + (0,) * 33
    E._xiangting_cached.cache_clear()
    assert E._xiangting_cached(counts, 0) == reference()._xiangting_cached(counts, 0)

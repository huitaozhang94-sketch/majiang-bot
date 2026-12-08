import copy

import pytest

from test_evening_action_features import evening_dependency,observation
from training import action_successors as A,evening_action_features as F
from training.offline_feature_cache import offline_feature_cache


def test_real_feature_values_are_exact_and_cached_vectors_cannot_be_mutated(evening_dependency):
    public=observation([0,0,2,2,4,6,8,9,9,11,11,13,15,17])
    action=dict(type='discard',tile=17)
    expected=F.features(public,action)
    original=F.features;helper=A.helpers
    with offline_feature_cache() as stats:
        first=F.features(public,action)
        assert first==expected
        first[0]=-100
        assert F.features(copy.deepcopy(public),copy.deepcopy(action))==expected
        assert stats['misses']==1 and stats['hits']==1
    assert F.features is original and A.helpers is helper


def test_invalid_private_state_is_not_hidden_by_a_previous_cache_hit(evening_dependency):
    public=observation([0,0,2,2,4,6,8,9,9,11,11,13,15,17])
    action=dict(type='discard',tile=17)
    original=F.features;helper=A.helpers
    with pytest.raises(ValueError):
        with offline_feature_cache():
            F.features(public,action)
            public['state']['wall']=[1,2]
            F.features(public,action)
    assert F.features is original and A.helpers is helper


def test_lru_eviction_and_nested_contexts_preserve_the_original_call_chain(evening_dependency):
    public=observation([0,0,2,2,4,6,8,9,9,11,11,13,15,17])
    first=dict(type='discard',tile=17);second=dict(type='discard',tile=0)
    original=F.features
    with offline_feature_cache(maxsize=1) as stats:
        a=F.features(public,first)
        F.features(public,second)
        assert F.features(public,first)==a
        assert stats['misses']==3 and stats['entries']==1
        outer=F.features
        with offline_feature_cache():assert F.features(public,first)==a
        assert F.features is outer
    assert F.features is original

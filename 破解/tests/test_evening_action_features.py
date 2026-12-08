import copy
import math
import sys
from types import ModuleType

import pytest

from training import action_successors as A
from training.payout_labels import public_observation
from test_full_action_targets import physical_root


@pytest.fixture
def evening_dependency(monkeypatch):
    A.helpers()
    import room_rules
    import decision_value
    from live_advice.evening_room_scoring import make_adapter
    adapter = make_adapter(room_rules)
    for module in tuple(sys.modules.values()):
        if isinstance(module, ModuleType) and vars(module).get('RR') is room_rules:
            monkeypatch.setattr(module, 'RR', adapter)
    monkeypatch.setitem(sys.modules, 'room_rules', adapter)
    assert decision_value.RR is adapter
    return adapter


def observation(hand):
    result = public_observation(physical_root(hand))
    result['room'] = '511135'
    result['state']['room_options']['byChaHuaZhuXianZhi'] = 1
    return result


def test_unready_features_have_actual_positive_route_distances(evening_dependency):
    from training import evening_action_features as F, full_action_features as base
    obs = observation([0, 0, 2, 2, 4, 6, 8, 9, 9, 11, 11, 13, 15, 17])
    action = {'type': 'discard', 'tile': 17}
    before = copy.deepcopy(obs)
    vector = F.features(obs, action)
    values = dict(zip(F.FEATURE_NAMES, vector))
    assert len(vector) == len(base.FEATURE_NAMES) + 12
    assert vector[:len(base.FEATURE_NAMES)] == base.features(obs, action)
    assert values['shape_mean_shanten_div6'] > 0
    assert values['shape_mean_mean_pattern_div32'] == 0
    assert values['route_flush_distance_div14'] > 0
    assert values['route_seven_pairs_distance_div14'] > 0
    assert values['route_flush_feasible'] == values['route_seven_pairs_feasible'] == 1
    assert all(math.isfinite(value) and 0 <= value <= 1 for value in vector)
    assert obs == before


@pytest.mark.parametrize('kind', ['an', 'bu'])
def test_kong_uses_the_smaller_pre_replacement_concealed_hand(evening_dependency, kind):
    from training import evening_action_features as F
    obs = observation([4, 4, 4, 4, 0, 2, 6, 8, 9, 10, 12, 14, 16, 17])
    if kind == 'bu':
        obs['state']['hand'] = [tile for tile in obs['state']['hand'] if tile != A.tile(4)] + [A.tile(4)]
        obs['state']['melds'] = [{'type': 'peng', 'tiles': [A.tile(4)] * 3, 'from_who': 3}]
    before = copy.deepcopy(obs)
    values = dict(zip(F.FEATURE_NAMES, F.features(obs, {'type': 'gang', 'tile': 4, 'kind': kind})))
    assert values['replacement_pending'] == 1
    assert values['route_flush_distance_div14'] > 0
    assert values['route_seven_pairs_feasible'] == 0
    assert values['route_seven_pairs_distance_div14'] == 1
    assert obs == before


def test_four_public_copies_cannot_supply_a_route_completion(evening_dependency):
    from training import evening_action_features as F
    obs = observation([0, 0, 2, 2, 4, 6, 8, 9, 9, 11, 11, 13, 15, 17])
    # Existing own melds consume sixteen physical tiles. Only 8万 remains
    # concealed after discarding 9万; the other three 8万 are in the river.
    obs['state']['hand'] = [A.tile(7), A.tile(8)]
    obs['state']['melds'] = [
        {'type': 'gang', 'tiles': [A.tile(code)] * 4, 'from_who': 0, 'kind': 'an'}
        for code in [0, 2, 4, 6]
    ]
    obs['state']['river'] = [A.tile(code) for code in [1, 3, 5] for _ in range(4)] + [A.tile(7)] * 3 + [A.tile(8)] * 3
    obs['state']['discards'] = {'0': [], '1': list(obs['state']['river']), '2': [], '3': []}
    obs['available'] = ['discard']
    values = dict(zip(F.FEATURE_NAMES, F.features(obs, {'type': 'discard', 'tile': 8})))
    assert values['route_flush_feasible'] == 0
    assert values['route_flush_distance_div14'] == 1


@pytest.mark.parametrize('mutation', ['hidden', 'fifth_copy', 'unknown_rule', 'illegal_action', 'wrong_turn'])
def test_unknown_or_illegal_inputs_are_rejected(evening_dependency, mutation):
    from training import evening_action_features as F
    obs = observation([4, 4, 4, 4, 0, 2, 6, 8, 9, 10, 12, 14, 16, 17])
    action = {'type': 'discard', 'tile': 17}
    if mutation == 'hidden':
        obs['state']['wall'] = [1, 2]
    elif mutation == 'fifth_copy':
        obs['state']['river'].append(A.tile(4))
    elif mutation == 'unknown_rule':
        del obs['state']['room_options']['byChaHuaZhuXianZhi']
    elif mutation == 'illegal_action':
        action = {'type': 'gang', 'tile': 17, 'kind': 'an'}
    else:
        obs['state']['is_my_turn'] = False
    with pytest.raises(ValueError):
        F.features(obs, action)


def test_missing_scoring_dependency_is_explicit(monkeypatch, evening_dependency):
    from training import evening_action_features as F
    obs = observation([0, 0, 2, 2, 4, 6, 8, 9, 9, 11, 11, 13, 15, 17])
    monkeypatch.setitem(sys.modules, 'room_rules', evening_dependency.legacy)
    with pytest.raises(ValueError, match='scoring'):
        F.features(obs, {'type': 'discard', 'tile': 17})

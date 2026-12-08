from collections import Counter
from itertools import combinations_with_replacement
import copy
import json
from pathlib import Path
import random

import numpy as np
from engine import mj_engine as E
from training import native_route_distance as D


def counts(values, size=9):
    c = Counter(values)
    return tuple(c[i] for i in range(size))


def test_equal_material_can_have_different_actual_completion_distance():
    assert D.flush_distance(counts([0, 0, 1, 1]), 3, (4,) * 9) == 1
    assert D.flush_distance(counts([0, 2, 4, 6]), 3, (4,) * 9) == 2


def test_quad_cannot_supply_a_fifth_copy_for_the_remaining_meld_and_pair():
    assert D.flush_distance(counts([0, 0, 0, 0]), 3, (4,) * 9) == 2
    assert D.flush_distance(counts([4]), 4, counts([4])) is None


def test_complete_flush_seven_pairs_and_public_exhaustion():
    held = counts([0, 0, 0, 0, 2, 2, 4, 4, 5, 5, 6, 6, 7, 7])
    assert D.flush_distance(held, 0, (4,) * 9) == 0
    assert D.pair_distance(held + (0,) * 18, 2, (4,) * 27) == 0
    assert D.pair_distance((1,) + (0,) * 26, 2, (1,) + (0,) * 26) is None


def test_late_flush_distance_matches_independent_complete_hand_enumeration():
    winning = [counts(hand) for hand in combinations_with_replacement(range(9), 5)
               if max(Counter(hand).values()) <= 4 and E.is_hu(list(hand), 3)]
    rng = random.Random(913)
    for _ in range(50):
        hand = [rng.randrange(9) for _ in range(4)]
        h = counts(hand)
        expected = min(5 - sum(min(a, b) for a, b in zip(h, target)) for target in winning)
        assert D.flush_distance(h, 3, (4,) * 9) == expected


def test_public_feature_encoding_is_finite_nonmutating_and_auto_is_zero():
    root = Path(__file__).resolve().parents[1]
    game = json.loads((root / 'diagnostics/20261117-native-route-value/games/850000.json').read_text(encoding='utf8'))
    obs = game['root']['observation']
    before = copy.deepcopy(obs)
    for route in game['root']['routes']:
        vector = D.encode(obs, route)
        assert len(vector) == len(D.FEATURES) and np.isfinite(vector).all()
        if route['mode'] == 'auto':
            assert not any(vector)
    assert obs == before
    obs['state']['hidden_hands'] = [[0]]
    try:
        D.encode(obs, {'mode': 'flush', 'suit': 0})
    except ValueError:
        pass
    else:
        raise AssertionError('concealed-opponent input must be rejected')

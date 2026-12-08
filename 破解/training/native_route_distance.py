"""Public structural completion distance, not a winning probability.

Distance is the fewest new concealed tiles needed to match a complete legal
target, respecting four physical copies and already exposed own meld slots.
Public inventory only bounds feasibility; unseen tiles may be in peers' hands.
"""
from collections import Counter
from functools import lru_cache
from itertools import combinations_with_replacement, product
import numpy as np
from . import native_route_features as BASE
from .native_route_policy import candidate_routes, code, N
from srv.tile_state import visible_counts

EXTRA = ('distance', 'distance_squared', 'extra_draws', 'feasible',
         'distance_x_material', 'distance_x_opponent_lacks')
FEATURES = BASE.FEATURES + tuple(kind + ':' + name for kind in ('flush', 'seven_pairs') for name in EXTRA)
SCHEMA = 'complete-native-route-public-distance-features-v1'


def _counts(held, caps, size):
    if (len(held) != size or len(caps) != size
            or any(type(v) is not int or not 0 <= v <= 4 for v in (*held, *caps))
            or any(a > b for a, b in zip(held, caps))):
        raise ValueError('physical held and maximum attainable counts required')


@lru_cache(maxsize=5)
def _flush_targets(melds):
    if type(melds) is not int or not 0 <= melds <= 4:
        raise ValueError('legal exposed meld count required')
    groups = [(c, c, c) for c in range(9)] + [(c, c + 1, c + 2) for c in range(7)]
    targets = set()
    for selected in combinations_with_replacement(groups, 4 - melds):
        hist = Counter(t for group in selected for t in group)
        for pair in range(9):
            row = tuple(hist[i] + (2 if i == pair else 0) for i in range(9))
            if max(row) <= 4:
                targets.add(row)
    if not melds:
        targets.update(tuple(2 * v for v in pairs) for pairs in product(range(3), repeat=9) if sum(pairs) == 7)
    values = np.asarray(sorted(targets), dtype=np.int16)
    values.flags.writeable = False
    return values


def flush_distance(held, melds, caps):
    _counts(held, caps, 9)
    targets = _flush_targets(melds)
    valid = targets[np.all(targets <= np.asarray(caps), axis=1)]
    if not len(valid):
        return None
    overlap = np.minimum(valid, np.asarray(held)).sum(axis=1)
    return int(14 - 3 * melds - overlap.max())


def pair_distance(held, lack, caps):
    _counts(held, caps, 27)
    if type(lack) is not int or lack not in range(3):
        raise ValueError('known declared lack required')
    # For each tile type choose zero, one or two target pair units. A quad
    # contributes two pairs and cannot manufacture a fifth copy.
    best = {0: 0}
    for tile in range(27):
        if tile // 9 == lack:
            continue
        nxt = {}
        for units, retained in best.items():
            for take in range(caps[tile] // 2 + 1):
                if units + take <= 7:
                    key = units + take
                    nxt[key] = max(nxt.get(key, -1), retained + min(held[tile], 2 * take))
        best = nxt
    return None if 7 not in best else 14 - best[7]


def encode(obs, route):
    if route not in candidate_routes(obs):
        raise ValueError('publicly eligible complete route required')
    x = list(BASE.encode(obs, route))
    if route['mode'] == 'auto':
        return x + [0.] * (2 * len(EXTRA))
    state = N._canonical_state(obs)
    held = Counter(code(t) for t in state['hand'])
    visible = visible_counts(state)
    caps = tuple(held[t] + max(0, 4 - visible.get(t, 0)) for t in range(27))
    own = tuple(held[t] for t in range(27))
    if route['mode'] == 'flush':
        suit = route['suit']
        distance = flush_distance(own[suit * 9:suit * 9 + 9], len(state.get('melds') or []),
                                  caps[suit * 9:suit * 9 + 9])
        material = (sum(own[suit * 9:suit * 9 + 9]) + 3 * len(state.get('melds') or [])) / 14
        dqs = state['dingque_suits']
        peer_lacks = sum(str(p) != str(state['my_index']) and lack == suit for p, lack in dqs.items()) / 3
    else:
        distance = pair_distance(own, state['dingque_suit'], caps)
        material = sum(n // 2 for t, n in held.items() if t // 9 != state['dingque_suit']) / 7
        peer_lacks = 0.
    feasible = distance is not None
    dist = 15 if distance is None else distance
    native_draws = max(0, BASE.M.xiangting(list(held.elements()), len(state.get('melds') or [])) + 1)
    z = [dist / 14, dist * dist / 196, max(0, dist - native_draws) / 14,
         float(feasible), dist * material / 14, dist * peer_lacks / 14]
    x += z + [0.] * len(EXTRA) if route['mode'] == 'flush' else [0.] * len(EXTRA) + z
    if len(x) != len(FEATURES) or not np.isfinite(x).all():
        raise ValueError('finite public route-distance features required')
    return x


def choose(obs, model):
    if model.get('feature_schema') != SCHEMA or model.get('features') != list(FEATURES):
        raise ValueError('exact public route-distance schema required')
    routes = candidate_routes(obs)
    weights = np.asarray(model['weights'])
    if weights.shape != (len(FEATURES),) or not np.isfinite(weights).all():
        raise ValueError('finite route-distance coefficients required')
    margin = model['minimum_predicted_gain']
    if type(margin) not in (int, float) or not np.isfinite(margin) or margin < 0:
        raise ValueError('nonnegative cash margin required')
    predicted = np.asarray([encode(obs, route) for route in routes]) @ weights
    best = int(np.argmax(predicted))
    return routes[best] if predicted[best] > margin else routes[0]

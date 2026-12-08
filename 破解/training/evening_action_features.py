"""Public own-turn action features for the confirmed evening room rules.

Completion distances count required new tiles, including before tenpai. Public
inventory bounds route feasibility. Distances carry no probability or payout
interpretation, and a kong projection remains before its replacement draw.
"""
from collections import Counter
import math

from engine import mj_engine as E
from live_advice.evening_room_scoring import RULES_SHA256, VERSION as SCORING_VERSION
from . import action_successors as A
from . import full_action_features as BASE
from .native_route_distance import flush_distance, pair_distance


FEATURE_VERSION = 'evening-own-turn-public-route-distance-v1'
ROUTE_NAMES = [
    'route_flush_distance_div14', 'route_flush_feasible', 'route_flush_extra_draws_div14',
    'route_seven_pairs_distance_div14', 'route_seven_pairs_feasible',
    'route_seven_pairs_extra_draws_div14',
]
INTERACTIONS = [
    ('route_flush_distance_div14', 'context_remaining_div55'),
    ('route_flush_extra_draws_div14', 'context_remaining_div55'),
    ('route_seven_pairs_distance_div14', 'context_remaining_div55'),
    ('route_seven_pairs_extra_draws_div14', 'context_remaining_div55'),
    ('route_flush_distance_div14', 'context_maximum_peer_threat'),
    ('route_seven_pairs_distance_div14', 'context_maximum_peer_threat'),
]
FEATURE_NAMES = list(BASE.FEATURE_NAMES) + ROUTE_NAMES + [a + '*' + b for a, b in INTERACTIONS]


def _route_values(state, evidence):
    _, tile_code = A.helpers()
    hand = [tile_code(tile) for tile in state['hand']]
    melds = state.get('melds') or []
    if len(hand) + 3 * len(melds) != 13:
        raise ValueError('13-equivalent pre-replacement successor required')
    held = Counter(hand)
    own = tuple(held[tile] for tile in range(27))
    caps = tuple(held[tile] + max(0, 4 - evidence['counts'].get(tile, 0)) for tile in range(27))
    lack = state['dingque_suit']
    declared_suits = {tile_code(tile) // 9 for meld in melds for tile in meld['tiles']}
    flush = []
    for suit in range(3):
        if suit == lack or declared_suits - {suit}:
            continue
        distance = flush_distance(own[suit * 9:suit * 9 + 9], len(melds), caps[suit * 9:suit * 9 + 9])
        if distance is not None:
            flush.append(distance)
    distances = [min(flush) if flush else None,
                 pair_distance(own, lack, caps) if not melds else None]
    ordinary_draws = max(0, E.xiangting(hand, len(melds)) + 1)
    values = []
    for distance in distances:
        # An impossible route has an explicit zero feasibility indicator and
        # a maximal distance value; it cannot resemble a completed route.
        bounded = 14 if distance is None else distance
        values.extend([bounded / 14, float(distance is not None),
                       max(0, bounded - ordinary_draws) / 14])
    return values


def features(observation, action):
    state, evidence = A.public_state(observation)
    import room_rules as RR
    import decision_value as V
    if (getattr(RR, 'version', None) != SCORING_VERSION or V.RR is not RR
            or RR.fingerprint(state.get('room_options') or {}) != RULES_SHA256):
        raise ValueError('installed matching evening scoring and complete room options required')
    if (not isinstance(action, dict) or action.get('type') not in ('discard', 'gang')
            or (action.get('type') == 'gang' and action.get('kind') not in ('an', 'bu'))):
        raise ValueError('evening own-turn discard or concealed/added kong required')
    projection = A.project(observation, action)
    if len(projection['branches']) != 1:
        raise ValueError('one own-turn public successor required')
    base = BASE.features(observation, action)
    route = _route_values(projection['branches'][0]['state'], evidence)
    named = dict(zip(BASE.FEATURE_NAMES, base))
    named.update(zip(ROUTE_NAMES, route))
    result = base + route + [named[a] * named[b] for a, b in INTERACTIONS]
    if len(result) != len(FEATURE_NAMES) or any(not math.isfinite(v) or not 0 <= v <= 1 for v in result):
        raise ValueError('finite bounded evening public action features required')
    return result

"""Paired complete-terminal cash residuals for evening own-turn actions.

Each action row contains three matched scenario slots, with repeated physical
worlds allowed for short or repeated-tile walls. Hands, roots and actions
receive balanced training weight. Candidate cash is compared with the same
frozen native baseline, whose predicted residual is exactly zero.
"""
from collections import Counter, defaultdict
import math

import numpy as np

from . import evening_action_features as F
from .full_action_model import pool_digest, valid_action


LABEL = 'mean3_evening_complete_future_cash_v1'
KIND = 'evening-own-turn-paired-terminal-cash-ridge-v1'
BASELINE_NAMES = ['context_' + name for name in F.BASE.CONTEXT_NAMES] + F.ROUTE_NAMES + [
    'shape_mean_shanten_div6', 'shape_mean_closed', 'conditional_kong_units_div6',
]
FEATURE_NAMES = ['nonbaseline_bias'] + ['candidate_minus_baseline_' + name for name in F.FEATURE_NAMES[1:]] + [
    'baseline_' + name for name in BASELINE_NAMES]


def _inputs(vectors):
    if (not isinstance(vectors, list) or not vectors
            or any(not isinstance(vector, list) or len(vector) != len(F.FEATURE_NAMES)
                   or vector[0] != 1 or any(type(value) not in (int, float)
                   or not math.isfinite(value) or not 0 <= value <= 1 for value in vector)
                   for vector in vectors)):
        raise ValueError('bounded evening public action vectors required')
    return np.asarray(vectors, dtype=float)


def _residual_vectors(vectors, baseline_index):
    public = _inputs(vectors)
    if len(public) < 2 or type(baseline_index) is not int or baseline_index not in range(len(public)):
        raise ValueError('explicit baseline in a complete action pool required')
    delta = public - public[baseline_index]
    context = public[baseline_index, [F.FEATURE_NAMES.index(name) for name in BASELINE_NAMES]]
    result = np.column_stack([np.ones(len(public)), delta[:, 1:], np.tile(context, (len(public), 1))])
    result[baseline_index] = 0.
    return result


def arrays(rows):
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError('complete evening action rows required')
    _inputs([row.get('x') for row in rows])
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        worlds, cash = row.get('world_ids'), row.get('world_cash')
        kind = row.get('kind')
        if (not isinstance(row.get('hand_id'), str) or not row['hand_id']
                or not isinstance(row.get('root_id'), str) or not row['root_id']
                or kind not in ('discard_ev', 'own_kong') or not valid_action(row.get('action'), kind)
                or type(row.get('baseline')) is not bool or row.get('label_semantics') != LABEL
                or row.get('terminal_complete') is not True or row.get('ledger_conserved') is not True
                or not isinstance(worlds, list) or len(worlds) != 3
                or any(not isinstance(world, str) or len(world) != 64
                       or any(c not in '0123456789abcdef' for c in world) for world in worlds)
                or not isinstance(cash, list) or len(cash) != 3
                or any(type(value) is not int for value in cash)):
            raise ValueError('complete paired three-slot terminal cash metadata required')
        groups[(row['hand_id'], row['root_id'])].append(index)
    hands = Counter(hand for hand, _ in groups)
    alternatives = len(rows) - len(groups)
    x = np.empty((len(rows), len(FEATURE_NAMES)))
    y = np.zeros(len(rows))
    weights = np.zeros(len(rows))
    for (hand, _), indices in groups.items():
        first = rows[indices[0]]
        actions = [rows[index]['action'] for index in indices]
        digest = pool_digest(actions)
        kind = first['kind']
        if (len(indices) < 2 or len({str(sorted(action.items())) for action in actions}) != len(indices)
                or sum(rows[index]['baseline'] for index in indices) != 1
                or any(rows[index]['kind'] != kind or rows[index]['world_ids'] != first['world_ids']
                       for index in indices)):
            raise ValueError('complete unique action pool and matching ordered worlds required')
        for index in indices:
            row = rows[index]
            legal = row.get('legal_actions')
            if (not isinstance(legal, list) or len(legal) != len(indices)
                    or any(not valid_action(action, kind) for action in legal)
                    or pool_digest(legal) != digest or type(row.get('pool_size')) is not int
                    or row['pool_size'] != len(indices) or row.get('pool_sha256') != digest):
                raise ValueError('all declared legal alternatives must be present in the complete pool')
        if kind == 'own_kong' and {action['type'] for action in actions} != {'gang', 'discard'}:
            raise ValueError('own-kong pool must include normal discards and all legal kongs')
        baseline = next(index for index in indices if rows[index]['baseline'])
        x[indices] = _residual_vectors([rows[index]['x'] for index in indices], indices.index(baseline))
        means = np.asarray([np.mean(rows[index]['world_cash']) for index in indices], dtype=float)
        if not np.isfinite(means).all():
            raise ValueError('finite mean complete cash required')
        y[indices] = means - means[indices.index(baseline)]
        for index in indices:
            if index != baseline:
                weights[index] = alternatives / (len(hands) * hands[hand] * (len(indices) - 1))
    return x, y, weights, groups


def fit(rows, *, l2=100.):
    if type(l2) not in (int, float) or not math.isfinite(l2) or l2 <= 0:
        raise ValueError('positive finite ridge regularization required')
    x, y, weights, groups = arrays(rows)
    regularizer = np.diag([0.] + [l2] * (len(FEATURE_NAMES) - 1))
    coefficients = np.linalg.solve(x.T @ (weights[:, None] * x) + regularizer, x.T @ (weights * y))
    if not np.isfinite(coefficients).all():
        raise ValueError('finite fitted cash coefficients required')
    return {
        'kind': KIND, 'label_semantics': LABEL, 'feature_version': F.FEATURE_VERSION,
        'room_rules_sha256': F.RULES_SHA256, 'scoring_version': F.SCORING_VERSION,
        'public_feature_names': list(F.FEATURE_NAMES), 'feature_names': FEATURE_NAMES,
        'heads': ['mean_future_cash_delta'], 'weights': coefficients.tolist(), 'l2': l2,
        'rows': len(rows), 'roots': len(groups), 'hands': len({row['hand_id'] for row in rows}),
        'worlds_per_root': 3, 'baseline_score': 0.,
        'world_sampling': 'three_matched_slots_with_possible_repeats',
        'unique_world_count_by_root': dict(Counter(
            str(len(set(rows[indices[0]]['world_ids']))) for indices in groups.values())),
        'weighting': 'equal_hands_equal_roots_equal_nonbaseline_actions',
        'production_enabled': False, 'real_room_profit_proven': False,
    }


def _coefficients(model):
    if (not isinstance(model, dict) or model.get('kind') != KIND or model.get('label_semantics') != LABEL
            or model.get('feature_version') != F.FEATURE_VERSION or model.get('feature_names') != FEATURE_NAMES
            or model.get('room_rules_sha256') != F.RULES_SHA256
            or model.get('scoring_version') != F.SCORING_VERSION
            or model.get('public_feature_names') != F.FEATURE_NAMES or model.get('worlds_per_root') != 3
            or model.get('heads') != ['mean_future_cash_delta'] or model.get('baseline_score') != 0.):
        raise ValueError('compatible evening terminal cash model required')
    weights = np.asarray(model.get('weights'), dtype=float)
    if weights.shape != (len(FEATURE_NAMES),) or not np.isfinite(weights).all():
        raise ValueError('finite compatible cash weights required')
    return weights


def predict_pool(model, vectors, *, baseline_index):
    scores = _residual_vectors(vectors, baseline_index) @ _coefficients(model)
    scores[baseline_index] = 0.
    if not np.isfinite(scores).all():
        raise ValueError('finite complete-pool cash predictions required')
    return scores.tolist()


def metrics(rows, model):
    x, targets, weights, groups = arrays(rows)
    predictions = x @ _coefficients(model)
    by_hand = defaultdict(list)
    for (hand, _), indices in groups.items():
        baseline = next(index for index in indices if rows[index]['baseline'])
        best = max(indices, key=lambda index: predictions[index])
        chosen = best if predictions[best] > 1e-10 else baseline
        by_hand[hand].append([targets[chosen], float(chosen != baseline),
                              max(targets[indices]) - targets[chosen]])
    means = np.asarray([np.mean(values, axis=0) for values in by_hand.values()])
    return {'hands': len(by_hand), 'roots': len(groups), 'action_rows': len(rows),
            'paired_cash_mse': float(np.average((predictions - targets) ** 2, weights=weights)),
            'zero_cash_mse': float(np.average(targets ** 2, weights=weights)),
            'mean_root_cash_delta': float(means[:, 0].mean()),
            'changed_root_fraction': float(means[:, 1].mean()),
            'mean_root_oracle_regret': float(means[:, 2].mean()),
            'scope': 'one-root intervention then frozen continuation, grouped by complete hand'}

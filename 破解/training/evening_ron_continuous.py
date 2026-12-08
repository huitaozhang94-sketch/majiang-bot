"""First-Ron cash regression using the complete bounded public feature vector."""
from collections import Counter
import math

import numpy as np

from . import terminal_features as features, evening_ron_model as legacy

KIND = 'evening-first-ron-public-continuous-cash-ridge-v1'
LABEL = legacy.LABEL
FEATURE_NAMES = list(features.FEATURE_NAMES)
L2_VALUES = (3, 30)


def matrix(vectors):
    if (not isinstance(vectors, list) or not vectors
            or any(not isinstance(vector, list) or len(vector) != len(FEATURE_NAMES)
                   or vector[0] != 1 or any(type(value) not in (int, float)
                   or not math.isfinite(value) or abs(value) > 1 + 1e-12 for value in vector)
                   for vector in vectors)):
        raise ValueError('Complete bounded public Ron vectors required')
    return np.asarray(vectors, dtype=float)


def fit(rows, hands, *, l2, source_sha256, rules_sha256):
    legacy.validate(rows, hands)
    if type(l2) not in (int, float) or not math.isfinite(l2) or l2 <= 0:
        raise ValueError('Positive finite cash regularization required')
    x = matrix([row['features']['hu'] for row in rows])
    y = np.asarray([sum(row['paired_cash_deltas']) / 3 for row in rows])
    counts = Counter(row['hand_id'] for row in rows)
    weights = np.asarray([1 / counts[row['hand_id']] for row in rows])
    regularizer = np.diag([0.] + [l2] * (len(FEATURE_NAMES) - 1))
    coefficients = np.linalg.solve(x.T @ (weights[:, None] * x) + regularizer, x.T @ (weights * y))
    if not np.isfinite(coefficients).all():
        raise ValueError('Finite cash coefficients required')
    return dict(kind=KIND, label_semantics=LABEL, feature_names=FEATURE_NAMES,
                weights=coefficients.tolist(), l2=l2, source_sha256=source_sha256, rules_sha256=rules_sha256,
                training_hands=list(hands), roots=len(rows),
                weighting='equal complete hands, equal seat roots within each hand',
                production_enabled=False, whole_game_profit_proven=False)


def predict(model, vector, *, source_sha256, rules_sha256):
    if (model.get('kind') != KIND or model.get('label_semantics') != LABEL
            or model.get('feature_names') != FEATURE_NAMES
            or model.get('source_sha256') != source_sha256 or model.get('rules_sha256') != rules_sha256):
        raise ValueError('Compatible continuous evening cash model required')
    x = matrix([vector])[0]
    weights = np.asarray(model.get('weights'), dtype=float)
    if weights.shape != x.shape or not np.isfinite(weights).all():
        raise ValueError('Finite compatible cash coefficients required')
    value = float(x @ weights)
    # This only removes an arithmetic cancellation within the dot-product
    # rounding bound. It adds no minimum expected-profit policy threshold.
    rounding_bound = float(np.abs(x) @ np.abs(weights)) * np.finfo(float).eps * (len(weights) + 1) * 4
    if not math.isfinite(value):
        raise ValueError('Finite cash prediction required')
    return 0. if abs(value) <= rounding_bound else value


def measure(rows, hands, score):
    legacy.validate(rows, hands)
    by_hand = {hand: [] for hand in hands}
    scored = []
    for row in rows:
        predicted = score(row)
        delta = sum(row['paired_cash_deltas']) / 3 if predicted > 0 else 0.
        by_hand[row['hand_id']].append(delta)
        scored.append(dict(hand_id=row['hand_id'], root_id=row['root_id'],
                           predicted_guo_minus_hu_cash=predicted, recommend_pass=predicted > 0,
                           selected_root_delta=delta))
    outcomes = {hand: sum(values) / len(values) if values else 0. for hand, values in by_hand.items()}
    return dict(complete_hands=len(hands), ron_roots=len(rows), outcomes=outcomes, rows=scored,
                mean_root_intervention_delta_per_complete_hand=sum(outcomes.values()) / len(hands),
                whole_game_profit_measured=False,
                scope='one first-Ron intervention, averaged over seat roots and complete hands')


def evaluate(rows, hands, model, **contract):
    return measure(rows, hands, lambda row: predict(model, row['features']['hu'], **contract))

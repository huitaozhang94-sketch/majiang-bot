"""Exact rational accumulation for evening first-Ron terminal cash estimates.

Complete three-world labels and equal-hand/root weights are rational. Keep
them exact through fitting so a true cash tie cannot become a Guo decision
because a floating-point cancellation leaves a tiny positive residue.
"""
from collections import Counter, defaultdict
from fractions import Fraction
import math

from . import evening_ron_model as legacy

context = legacy.context
CONFIGS = legacy.CONFIGS
LABEL = legacy.LABEL
KIND = 'evening-first-ron-public-context-exact-cash-v2'
PRIOR_HANDS = 8


def fit(rows, hands, config, *, source_sha256, rules_sha256):
    legacy.validate(rows, hands)
    if config not in CONFIGS:
        raise ValueError('Registered public context configuration required')
    roots = Counter(row['hand_id'] for row in rows)
    cash = defaultdict(Fraction)
    weights = defaultdict(Fraction)
    for row in rows:
        group = context.group(row['public_budget'], config)
        weight = Fraction(1, roots[row['hand_id']])
        cash[group] += weight * Fraction(sum(row['paired_cash_deltas']), 3)
        weights[group] += weight
    values = {group: cash[group] / (weight + PRIOR_HANDS) for group, weight in weights.items()}
    return dict(kind=KIND, label_semantics=LABEL, config=dict(config),
                values={group: float(value) for group, value in values.items()},
                rational_values={group: [value.numerator, value.denominator] for group, value in values.items()},
                group_hand_weights={group: float(weight) for group, weight in weights.items()},
                prior_hand_weight=PRIOR_HANDS, training_hands=list(hands), roots=len(rows),
                source_sha256=source_sha256, rules_sha256=rules_sha256,
                weighting='equal complete hands, equal seat roots within a hand',
                accumulation='exact rational three-world cash and equal-hand weights',
                production_enabled=False, whole_game_profit_proven=False)


def predict(model, budget, *, source_sha256, rules_sha256):
    if (model.get('kind') != KIND or model.get('label_semantics') != LABEL
            or model.get('source_sha256') != source_sha256 or model.get('rules_sha256') != rules_sha256
            or model.get('config') not in CONFIGS or model.get('prior_hand_weight') != PRIOR_HANDS):
        raise ValueError('Compatible exact evening Ron model required')
    group = context.group(budget, model['config'])
    pair = model['rational_values'].get(group)
    if pair is None:
        if group in model['values']:
            raise ValueError('Missing rational cash estimate')
        return 0.
    if (not isinstance(pair, list) or len(pair) != 2 or any(type(value) is not int for value in pair)
            or pair[1] <= 0):
        raise ValueError('Valid rational cash estimate required')
    value = float(Fraction(*pair))
    if not math.isfinite(value) or model['values'].get(group) != value:
        raise ValueError('Stored estimate differs from its exact rational cash value')
    return value

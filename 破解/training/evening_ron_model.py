"""Estimate Guo-minus-Hu terminal cash from evening public context only."""
from collections import Counter, defaultdict
import math

from . import confirmed_ron_context as context

KIND = 'evening-first-ron-public-context-cash-v1'
LABEL = 'evening-first-ron-mean3-guo-minus-hu-terminal-cash-v1'
CONFIGS = [dict(granularity=granularity, context_feature=feature)
           for granularity in ('coarse', 'fine')
           for feature in ('peer_pressure', 'sequence_support')]
PRIOR_HANDS = 8.


def validate(rows, hands):
    if not hands or len(set(hands)) != len(hands) or any(not isinstance(hand, str) for hand in hands):
        raise ValueError('Unique complete hand IDs required')
    seen = set()
    for row in rows:
        key = (row.get('hand_id'), row.get('root_id'))
        cash = row.get('paired_cash_deltas')
        worlds = row.get('world_ids')
        if (key[0] not in hands or not isinstance(key[1], str) or key in seen
                or row.get('label_semantics') != LABEL or row.get('terminal_complete') is not True
                or row.get('ledger_conserved') is not True or not isinstance(cash, list) or len(cash) != 3
                or any(type(value) is not int for value in cash)
                or row.get('mean_cash_delta') != sum(cash) / 3
                or not isinstance(worlds, list) or len(worlds) != 3
                or any(not isinstance(world, str) or len(world) != 64
                       or any(c not in '0123456789abcdef' for c in world) for world in worlds)):
            raise ValueError('Matched complete evening Ron labels required')
        seen.add(key)
        budget = row.get('public_budget')
        if (not isinstance(budget, dict) or any(type(value) not in (int, float)
                or not math.isfinite(value) for value in budget.values())):
            raise ValueError('Finite public budget features required')
        for config in CONFIGS:
            context.group(budget, config)


def fit(rows, hands, config, *, source_sha256, rules_sha256):
    validate(rows, hands)
    if config not in CONFIGS:
        raise ValueError('Registered public context configuration required')
    roots = Counter(row['hand_id'] for row in rows)
    cash, weights = defaultdict(float), defaultdict(float)
    for row in rows:
        group = context.group(row['public_budget'], config)
        weight = 1 / roots[row['hand_id']]
        cash[group] += weight * row['mean_cash_delta']
        weights[group] += weight
    return {'kind': KIND, 'label_semantics': LABEL, 'config': dict(config),
            'values': {group: cash[group] / (weight + PRIOR_HANDS) for group, weight in weights.items()},
            'group_hand_weights': dict(weights), 'prior_hand_weight': PRIOR_HANDS,
            'training_hands': list(hands), 'roots': len(rows),
            'source_sha256': source_sha256, 'rules_sha256': rules_sha256,
            'weighting': 'equal complete hands, equal seat roots within a hand',
            'production_enabled': False, 'whole_game_profit_proven': False}


def predict(model, budget, *, source_sha256, rules_sha256):
    if (model.get('kind') != KIND or model.get('label_semantics') != LABEL
            or model.get('source_sha256') != source_sha256 or model.get('rules_sha256') != rules_sha256
            or model.get('config') not in CONFIGS or model.get('prior_hand_weight') != PRIOR_HANDS):
        raise ValueError('Compatible evening Ron model required')
    value = model['values'].get(context.group(budget, model['config']), 0.)
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError('Finite terminal cash estimate required')
    return float(value)


def evaluate(rows, hands, model, *, source_sha256, rules_sha256):
    validate(rows, hands)
    by_hand = {hand: [] for hand in hands}
    scored = []
    for row in rows:
        estimate = predict(model, row['public_budget'], source_sha256=source_sha256, rules_sha256=rules_sha256)
        passed = estimate > 0
        gain = row['mean_cash_delta'] if passed else 0.
        by_hand[row['hand_id']].append(gain)
        scored.append({'hand_id': row['hand_id'], 'root_id': row['root_id'],
                       'predicted_guo_minus_hu_cash': estimate, 'recommend_pass': passed,
                       'paired_cash_deltas': row['paired_cash_deltas'], 'selected_root_delta': gain})
    outcomes = {hand: sum(values) / len(values) if values else 0. for hand, values in by_hand.items()}
    return {'complete_hands': len(hands), 'ron_roots': len(rows), 'outcomes': outcomes, 'rows': scored,
            'mean_root_intervention_delta_per_complete_hand': sum(outcomes.values()) / len(hands),
            'scope': 'one first-Ron intervention then frozen continuation, averaged across seat roots per hand',
            'whole_game_profit_measured': False}

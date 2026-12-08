"""Public evening-action adapter for experimental paired terminal cash trees."""
import numpy as np

from . import evening_action_features as F
from . import evening_action_model as reference
from . import paired_cash_trees as trees

KIND = 'evening-own-turn-paired-terminal-cash-trees-v1'


def paired_arrays(rows):
    # Reuse the existing strict checks for complete legal pools, the same three
    # worlds, full terminal ledgers and equal hand/root/action weights.
    _, target, weights, groups = reference.arrays(rows)
    raw = reference._inputs([row['x'] for row in rows])
    baseline = np.empty_like(raw)
    for indices in groups.values():
        anchor = next(index for index in indices if rows[index]['baseline'])
        baseline[indices] = raw[anchor]
    return raw, baseline, target, weights, groups


def fit(rows, **config):
    raw, baseline, target, weights, groups = paired_arrays(rows)
    result = trees.fit(raw, baseline, target, weights=weights, **config)
    result.update(kind=KIND, label_semantics=reference.LABEL,
                  feature_version=F.FEATURE_VERSION, room_rules_sha256=F.RULES_SHA256,
                  scoring_version=F.SCORING_VERSION, public_feature_names=list(F.FEATURE_NAMES),
                  heads=['mean_future_cash_delta'], worlds_per_root=3, baseline_score=0.,
                  rows=len(rows), roots=len(groups), hands=len({row['hand_id'] for row in rows}),
                  weighting='equal_hands_equal_roots_equal_nonbaseline_actions',
                  real_room_profit_proven=False, production_enabled=False)
    return result


def validate(model):
    if (not isinstance(model, dict) or model.get('kind') != KIND
            or model.get('label_semantics') != reference.LABEL
            or model.get('feature_version') != F.FEATURE_VERSION
            or model.get('room_rules_sha256') != F.RULES_SHA256
            or model.get('scoring_version') != F.SCORING_VERSION
            or model.get('public_feature_names') != F.FEATURE_NAMES
            or model.get('heads') != ['mean_future_cash_delta']
            or model.get('worlds_per_root') != 3 or model.get('baseline_score') != 0.):
        raise ValueError('Compatible public evening terminal cash tree model required')
    trees._validate(model, len(F.FEATURE_NAMES))


def predict_pool(model, vectors, *, baseline_index):
    validate(model)
    reference._inputs(vectors)
    return trees.predict_pool(model, vectors, baseline_index=baseline_index)


def score_rows(rows, model):
    validate(model)
    raw, baseline, _, _, _ = paired_arrays(rows)
    return trees.predict_pairs(model, raw, baseline)


def metrics(rows, model, *, hand_ids):
    if (not isinstance(hand_ids, list) or not hand_ids
            or any(not isinstance(hand, str) or not hand for hand in hand_ids)
            or len(set(hand_ids)) != len(hand_ids)):
        raise ValueError('Unique complete evaluation hand IDs required')
    if any(row['hand_id'] not in hand_ids for row in rows):
        raise ValueError('Action rows cross the complete hand partition')
    if not rows:
        validate(model)
        return dict(complete_hands=len(hand_ids), roots=0, action_rows=0,
                    mean_root_cash_delta=0., changed_root_fraction=0.,
                    whole_game_profit_measured=False)
    _, _, target, weights, groups = paired_arrays(rows)
    prediction = np.asarray(score_rows(rows, model))
    by_hand = {hand: [] for hand in hand_ids}
    for (hand, _), indices in groups.items():
        anchor = next(index for index in indices if rows[index]['baseline'])
        best = max(indices, key=lambda index: prediction[index])
        chosen = best if prediction[best] > 0 else anchor
        by_hand[hand].append([target[chosen], float(chosen != anchor)])
    means = np.array([np.mean(values, axis=0) if values else [0., 0.] for values in by_hand.values()])
    return dict(complete_hands=len(hand_ids), roots=len(groups), action_rows=len(rows),
                paired_cash_mse=float(np.average((prediction-target)**2, weights=weights)),
                zero_cash_mse=float(np.average(target**2, weights=weights)),
                mean_root_cash_delta=float(means[:, 0].mean()),
                changed_root_fraction=float(means[:, 1].mean()),
                whole_game_profit_measured=False,
                scope='one-root complete continuation labels; zero-root complete hands included')

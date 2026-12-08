import copy
import hashlib

import pytest


def rows(hands=4):
    from training import evening_action_features as F, evening_action_model as M
    pool = [{'type': 'discard', 'tile': 0}, {'type': 'discard', 'tile': 1}]
    result = []
    for hand in range(hands):
        for root in range(hand % 2 + 1):
            worlds = [hashlib.sha256(f'{hand}:{root}:{world}'.encode()).hexdigest() for world in range(3)]
            for index, action in enumerate(pool):
                vector = [1.] + [0.] * (len(F.FEATURE_NAMES) - 1)
                vector[F.FEATURE_NAMES.index('route_flush_distance_div14')] = index / 2
                result.append({
                    'hand_id': str(hand), 'root_id': f'{hand}-{root}', 'kind': 'discard_ev',
                    'action': action, 'baseline': index == 1, 'x': vector,
                    'legal_actions': pool, 'pool_size': len(pool), 'pool_sha256': M.pool_digest(pool),
                    'world_ids': list(worlds), 'world_cash': [hand * 10 + world - index * 8 for world in range(3)],
                    'terminal_complete': True, 'ledger_conserved': True, 'label_semantics': M.LABEL,
                })
    return result


def test_cash_residual_learns_preference_and_exact_baseline_zero():
    from training import evening_action_model as M
    data = rows()
    before = copy.deepcopy(data)
    model = M.fit(data, l2=1.)
    vectors = [row['x'] for row in data[:2]]
    score = M.predict_pool(model, vectors, baseline_index=1)
    assert score[0] > 0 and score[1] == 0
    shifted = copy.deepcopy(data)
    for row in shifted:
        row['world_cash'] = [cash + 1000 + world for world, cash in enumerate(row['world_cash'])]
    assert M.predict_pool(M.fit(shifted, l2=1.), vectors, baseline_index=1) == pytest.approx(score)
    assert data == before
    assert model['production_enabled'] is False
    assert model['heads'] == ['mean_future_cash_delta']


def test_same_hand_gets_equal_total_weight_despite_multiple_roots():
    from training import evening_action_model as M
    data = rows()
    _, _, weights, _ = M.arrays(data)
    totals = [sum(weight for row, weight in zip(data, weights) if row['hand_id'] == str(hand))
              for hand in range(4)]
    assert totals == pytest.approx([totals[0]] * 4)
    assert all(weight == 0 for row, weight in zip(data, weights) if row['baseline'])
    model = M.fit(data)
    metrics = M.metrics(data, model)
    assert metrics['hands'] == 4 and metrics['roots'] == 6
    assert metrics['mean_root_cash_delta'] > 0
    assert 'per29' not in metrics


@pytest.mark.parametrize('mutation', [
    'missing_action', 'declared_extra_action', 'wrong_pool_hash', 'duplicate_action',
    'wrong_world_order', 'invalid_world_hash', 'incomplete', 'bad_ledger', 'nonfinite',
    'float_cash', 'wrong_kind', 'missing_baseline', 'one_world', 'unknown_label',
])
def test_incomplete_or_inconsistent_paired_pools_are_rejected(mutation):
    from training import evening_action_model as M
    data = rows()
    if mutation == 'missing_action':
        data.pop(0)
    elif mutation == 'declared_extra_action':
        for row in data:
            row['legal_actions'] = row['legal_actions'] + [{'type': 'discard', 'tile': 2}]
    elif mutation == 'wrong_pool_hash':
        data[0]['pool_sha256'] = '0' * 64
    elif mutation == 'duplicate_action':
        data[0]['action'] = copy.deepcopy(data[1]['action'])
    elif mutation == 'wrong_world_order':
        data[0]['world_ids'].reverse()
    elif mutation == 'invalid_world_hash':
        data[0]['world_ids'][1] = 'unknown'
    elif mutation == 'incomplete':
        data[0]['terminal_complete'] = False
    elif mutation == 'bad_ledger':
        data[0]['ledger_conserved'] = False
    elif mutation == 'nonfinite':
        data[0]['x'][1] = float('nan')
    elif mutation == 'float_cash':
        data[0]['world_cash'][0] = .5
    elif mutation == 'wrong_kind':
        data[0]['kind'] = 'meld_response'
    elif mutation == 'missing_baseline':
        data[1]['baseline'] = False
    elif mutation == 'one_world':
        data[0]['world_cash'] = [0]
    else:
        data[0]['label_semantics'] = 'old_room_label'
    with pytest.raises(ValueError):
        M.fit(data)


def test_own_kong_requires_the_complete_discard_and_kong_pool():
    from training import evening_action_model as M
    data = rows(hands=1)
    data[0]['action'] = {'type': 'gang', 'tile': 0, 'kind': 'an'}
    pool = [row['action'] for row in data]
    for row in data:
        row.update(kind='own_kong', legal_actions=pool, pool_sha256=M.pool_digest(pool))
    assert M.fit(data)['roots'] == 1
    data[0]['action']['kind'] = 'ming'
    with pytest.raises(ValueError):
        M.fit(data)


def test_ties_keep_baseline_and_invalid_model_weights_are_rejected():
    from training import evening_action_model as M
    data = rows()
    for row in data:
        row['world_cash'] = [0, 0, 0]
    model = M.fit(data)
    assert M.metrics(data, model)['changed_root_fraction'] == 0
    model['weights'][0] = float('nan')
    with pytest.raises(ValueError):
        M.predict_pool(model, [row['x'] for row in data[:2]], baseline_index=1)


def test_model_requires_the_confirmed_scoring_and_room_rules():
    from training import evening_action_features as F, evening_action_model as M
    data = rows()
    model = M.fit(data)
    assert model['room_rules_sha256'] == F.RULES_SHA256
    assert model['scoring_version'] == F.SCORING_VERSION
    for field in ('room_rules_sha256', 'scoring_version'):
        changed = dict(model, **{field: 'legacy'})
        with pytest.raises(ValueError, match='compatible'):
            M.predict_pool(changed, [row['x'] for row in data[:2]], baseline_index=1)


@pytest.mark.parametrize('wall_size,different_tiles', [(1, False), (2, False), (2, True)])
def test_late_kong_with_repeated_physical_worlds_keeps_three_matched_slots(wall_size, different_tiles):
    from training import evening_action_model as M
    from training.future_wall_sampling import sample_future_wall
    from training.terminal_targets import root_digest
    from test_full_action_targets import physical_root

    env = physical_root([4, 4, 4, 4, 0, 2, 6, 8, 9, 10, 12, 14, 16, 17])
    retained = [env.wall.pop()]
    if wall_size == 2:
        tile = next(tile for tile in env.wall if tile != retained[0]) if different_tiles else retained[0]
        env.wall.remove(tile)
        retained.append(tile)
    env.discards[1].extend(env.wall)
    env.discard_history = copy.deepcopy(env.discards)
    env.wall = retained
    assert env.assert_invariants()
    pool = env.legal_actions()
    assert any(action['type'] == 'gang' for action in pool)
    ids = [root_digest(env)] + [root_digest(sample_future_wall(env, seed)) for seed in (0, 1)]
    assert len(set(ids)) == (2 if different_tiles else 1)
    template = rows(hands=1)[0]
    data = []
    for index, action in enumerate(pool):
        row = copy.deepcopy(template)
        row.update(kind='own_kong', action=action, baseline=index == 0,
                   world_ids=list(ids), world_cash=[0, 0, 0],
                   legal_actions=pool, pool_size=len(pool), pool_sha256=M.pool_digest(pool))
        data.append(row)
    model = M.fit(data)
    assert model['worlds_per_root'] == 3
    assert model['world_sampling'] == 'three_matched_slots_with_possible_repeats'
    assert model['unique_world_count_by_root'] == {str(len(set(ids))): 1}
    assert M.predict_pool(model, [row['x'] for row in data], baseline_index=0) == [0.] * len(data)

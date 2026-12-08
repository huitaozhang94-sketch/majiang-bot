import copy
import json

import numpy as np
import pytest

from training import paired_cash_trees as trees


def interaction_data():
    baseline = np.array([[context, 0.] for context in (0., 1.) for _ in range(12)])
    candidate = baseline.copy()
    candidate[:, 1] = 1.
    reward = np.where(baseline[:, 0] == 0, 4., -4.)
    return candidate, baseline, reward


def test_same_action_has_exact_zero_value_and_reversing_pair_reverses_value():
    x, b, y = interaction_data()
    model = trees.fit(x, b, y, depth=2, iterations=12, leaf_l2=0.1)
    assert trees.predict_pairs(model, b, b) == [0.] * len(b)
    assert np.allclose(trees.predict_pairs(model, x, b), -np.array(trees.predict_pairs(model, b, x)))


def test_learns_opposite_cash_choices_in_two_public_contexts():
    x, b, y = interaction_data()
    model = trees.fit(x, b, y, depth=2, iterations=12, leaf_l2=0.1)
    predicted = np.array(trees.predict_pairs(model, x, b))
    assert np.mean((predicted-y)**2) < 0.05
    assert np.all(np.diff(model['training_loss']) <= 1e-12)
    assert trees.predict_pool(model, [[0., 0.], [0., 1.]], baseline_index=0)[1] > 3
    assert trees.predict_pool(model, [[1., 0.], [1., 1.]], baseline_index=0)[1] < -3


def test_zero_cash_labels_never_invent_an_advantage():
    x, b, y = interaction_data()
    model = trees.fit(x, b, y*0, depth=2, iterations=4)
    assert model['trees'] == []
    assert trees.predict_pairs(model, x, b) == [0.] * len(b)


def test_json_roundtrip_preserves_decisions_and_exact_baseline_zero():
    x, b, y = interaction_data()
    model = trees.fit(x, b, y, depth=2, iterations=4)
    loaded = json.loads(json.dumps(model, allow_nan=False))
    assert trees.predict_pairs(model, x, b) == trees.predict_pairs(loaded, x, b)
    assert trees.predict_pool(loaded, [[0., 0.], [0., 1.]], baseline_index=1)[1] == 0.


def test_pair_weights_change_cash_fit_instead_of_counting_duplicated_rows():
    x = np.array([[0., 1.], [0., 1.]])
    b = np.zeros_like(x)
    model = trees.fit(x, b, np.array([4., -4.]), weights=np.array([9., 1.]),
                      depth=1, iterations=20, leaf_l2=0.)
    assert 3.1 < trees.predict_pairs(model, x[:1], b[:1])[0] < 3.3


@pytest.mark.parametrize('mutation', ['nan_x', 'infinite_reward', 'negative_weight', 'shape', 'zero_weight'])
def test_invalid_training_data_is_rejected(mutation):
    x, b, y = interaction_data()
    weights = np.ones(len(y))
    if mutation == 'nan_x': x[0, 0] = np.nan
    if mutation == 'infinite_reward': y[0] = np.inf
    if mutation == 'negative_weight': weights[0] = -1.
    if mutation == 'zero_weight': weights[:] = 0.
    if mutation == 'shape': b = b[:-1]
    with pytest.raises(ValueError): trees.fit(x, b, y, weights=weights)


def test_foreign_model_and_out_of_range_features_are_rejected():
    x, b, y = interaction_data()
    model = trees.fit(x, b, y, iterations=2)
    foreign = copy.deepcopy(model)
    foreign['schema'] = 'foreign'
    with pytest.raises(ValueError): trees.predict_pairs(foreign, x, b)
    broken = copy.deepcopy(model)
    broken['trees'][0]['feature'] = 2
    with pytest.raises(ValueError): trees.predict_pairs(broken, x, b)
    with pytest.raises(ValueError): trees.predict_pool(model, [[0., 0.]], baseline_index=-1)

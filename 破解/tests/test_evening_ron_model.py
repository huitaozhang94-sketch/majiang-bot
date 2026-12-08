import copy
import hashlib

import pytest
from training import evening_ron_model as model


def row(hand, root, delta):
    return dict(hand_id=hand, root_id=root, paired_cash_deltas=[delta] * 3,
                mean_cash_delta=float(delta), label_semantics=model.LABEL,
                terminal_complete=True, ledger_conserved=True,
                world_ids=[hashlib.sha256(b'same world').hexdigest()] * 3,
                public_budget=dict(budget_ratio_feature=2., future_ron_capacity_feature=.5,
                                   maximum_peer_threat_feature=.1, sequence_companion_support_feature=.5))


def test_equal_hand_weights_preserve_result_with_more_seat_roots():
    config = model.CONFIGS[0]
    one = [row('a', 'a-1', 8), row('b', 'b-1', -2)]
    many = one + [row('a', 'a-2', 8), row('a', 'a-3', 8)]
    kwargs = dict(source_sha256='source', rules_sha256='rules')
    first = model.fit(one, ['a', 'b'], config, **kwargs)
    second = model.fit(many, ['a', 'b'], config, **kwargs)
    assert first['values'] == second['values']
    assert sum(second['group_hand_weights'].values()) == pytest.approx(2.)
    result = model.evaluate(many, ['a', 'b', 'no_ron'], second, **kwargs)
    assert result['outcomes'] == {'a': 8., 'b': -2., 'no_ron': 0.}
    assert result['mean_root_intervention_delta_per_complete_hand'] == 2.


def test_source_and_rule_mismatch_prevent_cross_room_model_use():
    data = [row('a', 'a-1', 8)]
    fitted = model.fit(data, ['a'], model.CONFIGS[0], source_sha256='a', rules_sha256='new')
    with pytest.raises(ValueError):
        model.predict(fitted, data[0]['public_budget'], source_sha256='a', rules_sha256='old')
    assert not fitted['production_enabled']


@pytest.mark.parametrize('change', ['split', 'cash', 'incomplete', 'duplicate', 'worlds'])
def test_partial_or_cross_split_labels_rejected(change):
    data = [row('a', 'a-1', 8)]
    if change == 'split': data[0]['hand_id'] = 'heldout'
    if change == 'cash': data[0]['paired_cash_deltas'][0] = 4
    if change == 'incomplete': data[0]['terminal_complete'] = False
    if change == 'duplicate': data.append(copy.deepcopy(data[0]))
    if change == 'worlds': data[0]['world_ids'].pop()
    with pytest.raises(ValueError):
        model.fit(data, ['a'], model.CONFIGS[0], source_sha256='a', rules_sha256='new')

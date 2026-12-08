import copy
import hashlib

import pytest

from training import evening_ron_continuous as model


def row(hand, number, remaining, cash):
    x = [0.] * len(model.FEATURE_NAMES)
    x[0] = 1.
    x[model.FEATURE_NAMES.index('context_remaining_div55')] = remaining
    return dict(hand_id=hand, root_id=f'{hand}-{number}', paired_cash_deltas=[cash] * 3,
                mean_cash_delta=float(cash), label_semantics=model.LABEL,
                terminal_complete=True, ledger_conserved=True,
                world_ids=[hashlib.sha256(b'world').hexdigest()] * 3,
                features=dict(hu=x), public_budget=dict(budget_ratio_feature=2.,
                    future_ron_capacity_feature=.5, maximum_peer_threat_feature=.1,
                    sequence_companion_support_feature=.5))


def test_continuous_public_wall_information_can_distinguish_same_coarse_budget():
    rows = [row('early', 0, 1., 8), row('late', 0, 0., -8)]
    contract = dict(source_sha256='source', rules_sha256='rules')
    fitted = model.fit(rows, ['early', 'late'], l2=.01, **contract)
    assert model.predict(fitted, rows[0]['features']['hu'], **contract) > 0
    assert model.predict(fitted, rows[1]['features']['hu'], **contract) < 0
    assert not fitted['production_enabled']


def test_equal_hand_weighting_does_not_give_a_multi_root_hand_extra_weight():
    rows = [row('a', 0, 1., 8), row('b', 0, 0., -2)]
    more = rows + [row('a', 1, 1., 8), row('a', 2, 1., 8)]
    contract = dict(source_sha256='source', rules_sha256='rules')
    first = model.fit(rows, ['a', 'b'], l2=3, **contract)
    second = model.fit(more, ['a', 'b'], l2=3, **contract)
    assert first['weights'] == pytest.approx(second['weights'])
    assert model.evaluate(rows, ['a', 'b', 'no_ron'], first, **contract)['outcomes']['no_ron'] == 0


def test_zero_cash_cannot_create_a_pass_and_mismatched_public_vectors_are_rejected():
    rows = [row('a', 0, 1., 0), row('b', 0, 0., 0)]
    contract = dict(source_sha256='source', rules_sha256='rules')
    fitted = model.fit(rows, ['a', 'b'], l2=3, **contract)
    assert model.predict(fitted, rows[0]['features']['hu'], **contract) == 0
    with pytest.raises(ValueError):
        model.predict(fitted, rows[0]['features']['hu'] + [1.], **contract)
    with pytest.raises(ValueError):
        model.predict(fitted, rows[0]['features']['hu'], source_sha256='other', rules_sha256='rules')

from fractions import Fraction
import hashlib

import pytest

from training import evening_ron_model as legacy
from training import evening_ron_exact as exact


def row(hand, index, delta):
    return dict(hand_id=hand, root_id=f'{hand}-{index}', paired_cash_deltas=[delta] * 3,
                mean_cash_delta=float(delta), label_semantics=legacy.LABEL,
                terminal_complete=True, ledger_conserved=True,
                world_ids=[hashlib.sha256(b'world').hexdigest()] * 3,
                public_budget=dict(budget_ratio_feature=2., future_ron_capacity_feature=.5,
                                   maximum_peer_threat_feature=.1, sequence_companion_support_feature=.5))


def test_exact_zero_cash_cannot_become_a_positive_pass_recommendation():
    rows = [row('a', index, 1) for index in range(3)] + [row('b', index, -1) for index in range(3)]
    contract = dict(source_sha256='source', rules_sha256='rules')
    old = legacy.fit(rows, ['a', 'b'], legacy.CONFIGS[0], **contract)
    assert legacy.predict(old, rows[0]['public_budget'], **contract) > 0
    fitted = exact.fit(rows, ['a', 'b'], exact.CONFIGS[0], **contract)
    assert exact.predict(fitted, rows[0]['public_budget'], **contract) == 0


def test_actual_positive_cash_is_retained_without_an_added_profit_threshold():
    rows = [row('a', 0, 1), row('a', 1, 0), row('a', 2, 0)]
    contract = dict(source_sha256='source', rules_sha256='rules')
    fitted = exact.fit(rows, ['a'], exact.CONFIGS[0], **contract)
    assert exact.predict(fitted, rows[0]['public_budget'], **contract) == float(Fraction(1, 27))
    group = exact.context.group(rows[0]['public_budget'], exact.CONFIGS[0])
    fitted['values'][group] = 0.
    with pytest.raises(ValueError, match='rational'):
        exact.predict(fitted, rows[0]['public_budget'], **contract)

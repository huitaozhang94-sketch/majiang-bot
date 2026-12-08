from copy import deepcopy

import pytest

from live_advice import late_discard_advice


def ranked_rows():
    case = dict(net_value=1., risk_cost=.55, immediate_risk=.25, next_ready_chance=.22)
    base = {key: dict(case) for key in ('neutral', 'retention', 'higher_loss')}
    improved = {key: dict(case, net_value=1.45, risk_cost=.31, immediate_risk=.19,
                          next_ready_chance=.17) for key in base}
    return {3: dict(scenario_details=base), 7: dict(scenario_details=improved)}


def choose(rows):
    return late_discard_advice.auto_choice(rows, 3, {3: 1, 7: 1})


def test_consistent_net_edge_and_lower_risk_can_select_legal_same_distance_tile():
    assert choose(ranked_rows()) == 7


@pytest.mark.parametrize('change', [
    {'net_value': 1.08}, {'risk_cost': .57}, {'immediate_risk': .26},
    {'next_ready_chance': .05}, {'net_value': float('nan')},
])
def test_any_failed_scenario_keeps_baseline(change):
    rows = deepcopy(ranked_rows())
    rows[7]['scenario_details']['higher_loss'].update(change)
    assert choose(rows) == 3


def test_incomplete_comparison_or_shanten_change_keeps_baseline():
    rows = ranked_rows()
    assert late_discard_advice.auto_choice(rows, 3, {3: 1, 7: 2}) == 3
    rows[7]['scenario_details'].pop('retention')
    assert choose(rows) == 3

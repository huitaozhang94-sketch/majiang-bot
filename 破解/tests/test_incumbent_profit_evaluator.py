import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture


def evaluator():
    p=Path(__file__).parents[1]/'diagnostics/20261118-incumbent-iteration/evaluate_profit.py'
    spec=importlib.util.spec_from_file_location('incumbent_profit_test',p)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def test_evaluator_uses_installed_anchor_and_matches_frozen_improvement_actor():
    E=evaluator();I,data,text,digest,legal,features=fixture()
    model=I.fit(data,reference_json=text,reference_sha256=digest)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    actor=I.IncumbentImprovementPolicy(lambda p,a:legal[1],model,hero=0,features=features)
    row=E.decision(model,public,legal,legal[1],features=features)
    assert row['incumbent_action']==legal[0] and row['raw_native_action']==legal[1]
    assert row['selected_action']==actor(public,legal)==legal[1]
    assert row['scores'][legal.index(row['incumbent_action'])]==0
    assert row['override'] is True


def test_development_selection_uses_all_32_games_and_keeps_baseline_on_ties():
    E=evaluator()
    rows=[dict(arms=dict(baseline=dict(net_score=1),improvement=dict(net_score=1))) for _ in range(32)]
    assert E.choose(rows)=='retained'
    rows[-1]['arms']['improvement']['net_score']=2
    assert E.choose(rows)=='improvement'
    with pytest.raises(ValueError):E.choose(rows[:-1])


def test_ineligible_win_menu_is_not_treated_as_a_cash_decision():
    E=evaluator();public=dict(state=dict(stage='discard',is_my_turn=True,my_index=0))
    assert not E.eligible(public,[dict(type='zimo'),dict(type='discard',tile=1)])
    assert not E.eligible(dict(state=dict(stage='response',is_my_turn=False)),[dict(type='peng',tile=0),dict(type='guo')])

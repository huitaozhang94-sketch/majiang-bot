import copy
import importlib.util
from pathlib import Path

import numpy as np
import pytest


def analyzer():
    path=Path('diagnostics/20261118-incumbent-ranking/analyze_probe.py')
    assert path.exists(),'matched holdout wall-probe analysis is missing'
    spec=importlib.util.spec_from_file_location('test_wall_probe_analysis',path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def test_sampling_budgets_are_compared_on_exact_same_uninspected_wall_slots():
    A=analyzer();cash=np.zeros((32,2))
    cash[:3,1]=8;cash[3:16,1]=-2;cash[16:,1]=5
    result=A.root_comparisons(cash.tolist(),0)
    assert result['forward']['3']['selected_index']==1
    assert result['forward']['8']['selected_index']==1
    assert result['forward']['16']['selected_index']==0
    for n in ('3','8','16'):
        row=result['forward'][n]
        assert row['evaluation_slots']==list(range(16,32))
        assert not set(row['selection_slots']).intersection(row['evaluation_slots'])
    assert result['forward']['3']['evaluation_mean_delta']==5
    assert result['forward']['16']['evaluation_mean_delta']==0


def test_evaluation_returns_do_not_change_selected_actions_and_ties_keep_incumbent():
    A=analyzer();cash=[[0,1,1] for _ in range(32)]
    result=A.root_comparisons(cash,2)
    assert all(r['selected_index']==2 for r in result['forward'].values())
    for row in cash[16:]:row[0]=1000
    changed=A.root_comparisons(cash,2)
    assert all(r['selected_index']==2 for r in changed['forward'].values())
    with pytest.raises(ValueError):A.root_comparisons(cash[:-1],2)


def test_aggregate_balances_whole_hands_and_roots_without_claiming_full_games():
    A=analyzer()
    cases=[]
    for seed,count,advantage in [(1,1,10),(2,3,-2)]:
        for j in range(count):
            cash=[[0,1] for _ in range(16)]+[[0,advantage] for _ in range(16)]
            cases.append(dict(seed=seed,root_id=f'{seed}-{j}',comparisons=A.root_comparisons(cash,0)))
    before=copy.deepcopy(cases);result=A.aggregate(cases)
    assert result['hands']==2 and result['roots']==4
    assert result['forward']['3']['mean_root_holdout_cash_delta']==4
    assert result['whole_game_profit_measured'] is False and 'normalized_29_net' not in result
    assert cases==before

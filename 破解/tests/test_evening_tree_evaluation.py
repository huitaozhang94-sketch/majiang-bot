import importlib.util
from pathlib import Path

import pytest


def evaluator():
    p=Path(__file__).parents[1]/'diagnostics/20261118-evening-paired-tree/evaluate_profit.py'
    spec=importlib.util.spec_from_file_location('tree_eval_tests',p)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_selection_includes_installed_baseline_and_retains_it_on_ties():
    e=evaluator()
    def row(a,b,c):return dict(arms={k:dict(net_score=v) for k,v in zip(['baseline','linear','tree'],[a,b,c])})
    assert e.choose([row(4,4,4)])=='retained'
    assert e.choose([row(0,4,4)])=='linear'
    assert e.choose([row(0,2,5),row(0,0,-1)])=='tree'


def test_exact_zero_tree_scores_keep_baseline_and_no_hu_is_overridden():
    e=evaluator()
    from training import evening_action_tree as t
    fixture=e.module('tree_eval_fixture',Path(__file__).with_name('test_evening_action_model.py'))
    rows=fixture.rows()
    for row in rows:row['world_cash']=[0,0,0]
    model=t.fit(rows,min_leaf=1)
    legal=[r['action'] for r in rows[:2]]
    baseline=legal[1]
    features=lambda public,action:next(r['x'] for r in rows[:2] if r['action']==action)
    p=e.Policy(lambda public,actions:baseline,model,features=features)
    public=dict(state=dict(stage='discard',is_my_turn=True))
    assert p(public,legal)==baseline and p.decisions[0]['scores']==[0.,0.]
    assert p.decisions[0]['override'] is False
    p.reset()
    win=[dict(type='zimo'),baseline]
    assert p(public,win)==baseline and p.decisions==[]


def test_positive_tree_preference_is_legal_and_reproducible_from_public_record():
    e=evaluator()
    from training import evening_action_tree as t
    fixture=e.module('tree_eval_positive_fixture',Path(__file__).with_name('test_evening_action_model.py'))
    rows=fixture.rows();model=t.fit(rows,min_leaf=1)
    legal=[r['action'] for r in rows[:2]]
    features=lambda public,action:next(r['x'] for r in rows[:2] if r['action']==action)
    p=e.Policy(lambda public,actions:legal[1],model,features=features)
    public=dict(state=dict(stage='discard',is_my_turn=True))
    assert p(public,legal)==legal[0]
    assert p.decisions[0]==e.decision(model,public,legal,legal[1],features=features)
    assert p.decisions[0]['override'] is True
    with pytest.raises(ValueError):e.decision(model,public,legal,dict(type='discard',tile=8),features=features)

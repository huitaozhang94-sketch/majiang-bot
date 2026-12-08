import copy
import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture


def evaluator():
    path=Path('diagnostics/20261118-compact-action-value-v2/evaluate_profit.py')
    assert path.exists(),'compact whole-game evaluator is missing'
    spec=importlib.util.spec_from_file_location('compact_profit_evaluation_test',path)
    E=importlib.util.module_from_spec(spec);spec.loader.exec_module(E)
    return E


def test_compact_decision_anchors_to_installed_policy_and_keeps_logit_semantics():
    E=evaluator()
    from training import compact_cash_ranking_v2 as C
    _,data,text,digest,legal,features=fixture()
    model=C.fit(data,reference_json=text,reference_sha256=digest)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    result=E.decision(model,public,legal,legal[1],features=features)
    assert result['incumbent_action']==legal[0] and result['selected_action']==legal[1]
    assert result['score_semantics']==C.SCORE
    zero=copy.deepcopy(model);zero['weights']=[0.]*len(zero['weights'])
    assert E.decision(zero,public,legal,legal[1],features=features)['selected_action']==legal[0]
    with pytest.raises(ValueError):E.decision(model,public,[dict(type='zimo'),*legal],legal[0],features=features)


def test_compact_actor_and_whole_game_evaluator_agree_on_choice():
    E=evaluator()
    from training import compact_cash_ranking_v2 as C
    _,data,text,digest,legal,features=fixture();model=C.fit(data,reference_json=text,reference_sha256=digest)
    native=lambda p,a:legal[1]
    policy=C.IncumbentImprovementPolicy(native,model,hero=0,features=features)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    assert E.decision(model,public,legal,legal[1],features=features)['selected_action']==policy(public,legal)

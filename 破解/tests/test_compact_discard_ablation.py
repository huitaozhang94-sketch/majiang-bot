import copy
import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture


def evaluator():
    path=Path('diagnostics/20261118-compact-discard-ablation/evaluate_profit.py')
    assert path.exists(),'discard-only ablation evaluator is missing'
    spec=importlib.util.spec_from_file_location('discard_ablation_test',path)
    E=importlib.util.module_from_spec(spec);spec.loader.exec_module(E)
    return E


@pytest.mark.parametrize('gang_index',[0,1])
def test_any_kong_menu_retains_the_incumbent_choice_without_forcing_a_kong(gang_index):
    E=evaluator()
    from training import compact_cash_ranking_v2 as C
    _,data,text,digest,original,features=fixture();model=C.fit(data,reference_json=text,reference_sha256=digest)
    legal=copy.deepcopy(original);legal[gang_index]=dict(type='gang',tile=legal[gang_index]['tile'],kind='an')
    by_tile={a['tile']:a for a in original}
    projected=lambda public,a:features(public,by_tile[a['tile']])
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    result=E.decision(model,public,legal,legal[1],features=projected)
    assert result['incumbent_action']==legal[0] and result['selected_action']==legal[0]
    assert result['override'] is False and result['scope_mask']=='retain_incumbent_on_any_kong_menu'


def test_non_kong_discard_menu_keeps_the_compact_choice():
    E=evaluator()
    from training import compact_cash_ranking_v2 as C
    _,data,text,digest,legal,features=fixture();model=C.fit(data,reference_json=text,reference_sha256=digest)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    result=E.decision(model,public,legal,legal[1],features=features)
    assert result['selected_action']==legal[1] and result['override'] is True

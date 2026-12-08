import copy
import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture
from training import endgame_cash_ranking as C


def evaluator():
    path=Path('diagnostics/20261118-endgame-curriculum/evaluate_profit.py')
    assert path.exists(),'fresh complete128 endgame evaluation is missing'
    spec=importlib.util.spec_from_file_location('endgame_profit_test',path)
    E=importlib.util.module_from_spec(spec);spec.loader.exec_module(E)
    return E


def test_runtime_matches_fitted_actor_and_preserves_every_kong_menu():
    E=evaluator();_,rows,text,digest,legal,features=fixture()
    model=C.fit(rows,reference_json=text,reference_sha256=digest)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    native=legal[1]
    actor=C.IncumbentImprovementPolicy(lambda p,a:native,model,hero=0,features=features)
    result=E.decision(model,public,legal,native,features=features)
    assert result['selected_action']==actor(public,legal)
    assert result['override'] is True
    assert result['score_semantics']==C.SCORE
    menu=copy.deepcopy(legal);menu[0]=dict(type='gang',tile=menu[0]['tile'],kind='an')
    mapping={a['tile']:a for a in legal}
    projected=lambda p,a:features(p,mapping[a['tile']])
    fallback=C.IncumbentImprovementPolicy(lambda p,a:a[1],model,hero=0,features=projected)
    result=E.decision(model,public,menu,menu[1],features=projected)
    assert result['selected_action']==fallback(public,menu)==menu[0]
    assert result['override'] is False
    assert result['scope_mask']=='retain_incumbent_on_any_kong_menu'
    with pytest.raises(ValueError):
        E.decision(model,public,[*legal,dict(type='hu')],native,features=features)


def test_train_only_selection_and_original_complete128_net_gate():
    E=evaluator()
    assert E.choose({'l2-3':dict(mean_root_cash_delta=-2),'l2-30':dict(mean_root_cash_delta=-1),
                     'l2-300':dict(mean_root_cash_delta=.1)})=='l2-300'
    with pytest.raises(ValueError):E.choose({f'l2-{v}':dict(mean_root_cash_delta=0) for v in (3,30,300)})
    assert E.net_goal(441,128) is False
    assert E.net_goal(442,128) is True
    for games in (29,32,127,129):
        with pytest.raises(ValueError):E.net_goal(2000,games)
    plan=E.plan()
    assert set(plan['phases'])=={'warm','heldout'}
    assert len(plan['phases']['heldout'])==128
    registry=E.runtime()['driver'].load(E.runtime()['driver'].REGISTRY)
    used={seed for r in registry
          for seeds in [r.get('seeds',[]),*r.get('phase_seeds',{}).values()] for seed in seeds}
    own={seed for r in E.runtime()['driver'].load(E.runtime()['driver'].REGISTRY)
         if r.get('run_path')==str(E.OUTPUT.resolve()) for seeds in r['phase_seeds'].values() for seed in seeds}
    assert not (set(plan['phases']['warm']+plan['phases']['heldout']) & (used-own))


def test_evaluator_binds_all_parent_and_tail_inputs_and_audited_selected_model():
    E=evaluator();files,paths=E.artifacts();driver=E.runtime()['driver']
    receipt=driver.load(E.HERE/'fit/formal/receipt.json')
    assert len(receipt['provenance']['input_files'])==139
    assert all(files[name]==sha for name,sha in receipt['provenance']['input_files'].items())
    model=driver.load(paths['improvement']);reference,_=C.validate(model)
    assert reference==driver.load(paths['baseline'])
    assert driver.sha(paths['improvement'])=='6ebd23f6b962ad17665288667c358908898abdafdb5d683857fa1e4cdda6bead'

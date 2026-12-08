import copy
import importlib

import pytest

from test_incumbent_cash_improvement import fixture


def learner():
    assert importlib.util.find_spec('training.endgame_cash_ranking') is not None,'endgame-aware value model is missing'
    return importlib.import_module('training.endgame_cash_ranking')


def test_endgame_context_is_explicit_and_potential_retains_reference_binding():
    C=learner();_,data,text,digest,legal,features=fixture()
    model=C.fit(data,reference_json=text,reference_sha256=digest)
    assert len(C.PUBLIC_NAMES)==30
    assert 'context_own_draw_horizon_div55*shape_min_shanten_div6' in C.PUBLIC_NAMES
    assert 'shape_mean_wait_future_local_capacity' in C.PUBLIC_NAMES
    assert model['training_scope']=='ordinary_discards_no_kong'
    assert C.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=0)[1]>0
    bad=copy.deepcopy(model);bad['training_scope']='all_actions'
    with pytest.raises(ValueError):C.validate(bad)


def test_scope_rejects_kong_training_and_keeps_incumbent_on_runtime_kong_menus():
    C=learner();_,data,text,digest,legal,features=fixture()
    model=C.fit(data,reference_json=text,reference_sha256=digest)
    bad=copy.deepcopy(data);bad[0]['kind']='own_kong'
    with pytest.raises(ValueError):C.fit(bad,reference_json=text,reference_sha256=digest)
    menu=copy.deepcopy(legal);menu[0]=dict(type='gang',tile=menu[0]['tile'],kind='an')
    mapping={a['tile']:a for a in legal}
    projected=lambda public,a:features(public,mapping[a['tile']])
    actor=C.IncumbentImprovementPolicy(lambda public,available:available[1],model,hero=0,features=projected)
    assert actor(dict(state=dict(my_index=0,stage='discard',is_my_turn=True)),menu)==menu[0]

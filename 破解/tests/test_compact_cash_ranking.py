import copy
import importlib

import numpy as np
import pytest

from test_incumbent_cash_improvement import fixture


def compact():
    assert importlib.util.find_spec('training.compact_cash_ranking') is not None,'compact shared action value is missing'
    return importlib.import_module('training.compact_cash_ranking')


def test_compact_projection_has_no_tile_coordinates_or_override_bias():
    C=compact();_,data,text,digest,_,_=fixture()
    from training import evening_action_model as M
    model=C.fit(data,reference_json=text,reference_sha256=digest,l2=3)
    assert len(C.PUBLIC_NAMES)==24 and len(model['projection'])==24
    selected={M.FEATURE_NAMES.index(name) for name in model['projection']}
    assert 0 not in selected
    assert all(weight==0 for i,weight in enumerate(model['weights']) if i not in selected)
    assert all('concealed_count_' not in name and not name.startswith('baseline_') for name in model['projection'])
    bad=copy.deepcopy(model);bad['weights'][0]=.1
    with pytest.raises(ValueError):C.validate(bad)


def test_same_absolute_ordering_under_different_baseline_indices():
    C=compact();_,data,text,digest,_,_=fixture()
    model=C.fit(data,reference_json=text,reference_sha256=digest,l2=3)
    vectors=[row['x'] for row in data[:2]]
    scores0=C.predict_pool(model,vectors,baseline_index=0)
    scores1=C.predict_pool(model,vectors,baseline_index=1)
    assert scores0[0]==0 and scores1[1]==0
    assert scores0[1]-scores0[0]==pytest.approx(scores1[1]-scores1[0])
    assert C.selected_index(scores0,0)==C.selected_index(scores1,1)==1


def test_unselected_coordinates_do_not_change_prediction_or_training():
    C=compact();_,data,text,digest,_,_=fixture()
    from training import evening_action_features as F
    changed=copy.deepcopy(data)
    index=F.FEATURE_NAMES.index('mean_concealed_count_0_div4')
    for row in changed:row['x'][index]=1-row['x'][index]
    model=C.fit(data,reference_json=text,reference_sha256=digest,l2=3)
    other=C.fit(changed,reference_json=text,reference_sha256=digest,l2=3)
    assert model['weights']==pytest.approx(other['weights'])
    from training import incumbent_cash_ranking as R
    with pytest.raises(ValueError):R.validate(model)


def test_compact_actor_preserves_wins_and_reference_model_binding():
    C=compact();_,data,text,digest,legal,features=fixture()
    model=C.fit(data,reference_json=text,reference_sha256=digest)
    actor=C.IncumbentImprovementPolicy(lambda public,menu:menu[-1],model,hero=0,features=features)
    assert actor(dict(state=dict(my_index=0,stage='discard',is_my_turn=True)),legal)==legal[1]
    for stage,menu in [('discard',[dict(type='zimo'),*legal]),('response',[dict(type='hu'),dict(type='guo')])]:
        assert actor(dict(state=dict(my_index=0,stage=stage,is_my_turn=True)),menu)==menu[-1]
    bad=copy.deepcopy(model);bad['reference_model_json']+=' '
    with pytest.raises(ValueError):C.validate(bad)

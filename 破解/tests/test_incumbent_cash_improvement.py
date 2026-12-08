import copy
import hashlib
import json

import pytest

from test_evening_action_model import rows
from test_frozen_incumbent_policy import model_and_vectors


def fixture():
    from training import incumbent_cash_improvement as I
    incumbent,legal,features=model_and_vectors()
    text=json.dumps(incumbent,sort_keys=True,allow_nan=False)
    digest=hashlib.sha256(text.encode()).hexdigest()
    data=rows()
    for row in data:
        row.update(baseline=row['action']==legal[0],reference_model_sha256=digest,
                   continuation_policy=I.POLICY,baseline_for_labels=I.POLICY)
        row['world_cash']=[0,1,2] if row['baseline'] else [8,9,10]
    return I,data,text,digest,legal,features


def test_new_model_is_bound_to_incumbent_and_cannot_load_as_raw_native_model():
    from training import evening_action_model as M
    I,data,text,digest,legal,_=fixture()
    before=copy.deepcopy(data)
    model=I.fit(data,reference_json=text,reference_sha256=digest,l2=1.)
    scores=I.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=0)
    assert scores[0]==0 and scores[1]>0
    assert model['kind']!=M.KIND and model['reference_model_sha256']==digest
    with pytest.raises(ValueError):M._coefficients(model)
    assert data==before and model['production_enabled'] is False


@pytest.mark.parametrize('field',['reference_model_sha256','continuation_policy','baseline_for_labels'])
def test_old_or_mixed_future_policy_rows_are_rejected(field):
    I,data,text,digest,_,_=fixture()
    data[0][field]='old-native-continuation'
    with pytest.raises(ValueError):I.fit(data,reference_json=text,reference_sha256=digest)


def test_zero_advantage_retains_incumbent_instead_of_reverting_to_native():
    I,data,text,digest,legal,features=fixture()
    for row in data:row['world_cash']=[0,0,0]
    model=I.fit(data,reference_json=text,reference_sha256=digest)
    actor=I.IncumbentImprovementPolicy(lambda p,a:legal[1],model,hero=0,features=features)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    assert actor(public,legal)==legal[0]
    public['state']['my_index']=1
    assert actor(public,legal)==legal[1]


def test_positive_improvement_and_model_mutation_are_handled_consistently():
    I,data,text,digest,legal,features=fixture()
    model=I.fit(data,reference_json=text,reference_sha256=digest)
    actor=I.IncumbentImprovementPolicy(lambda p,a:legal[1],model,hero=0,features=features)
    model['weights']=[0.]*len(model['weights'])
    assert actor(dict(state=dict(my_index=0,stage='discard',is_my_turn=True)),legal)==legal[1]


def test_reference_tampering_is_rejected_before_scoring():
    I,data,text,digest,_,_=fixture()
    with pytest.raises(ValueError):I.fit(data,reference_json=text+' ',reference_sha256=digest)
    model=I.fit(data,reference_json=text,reference_sha256=digest)
    model['reference_model_json']+=' '
    with pytest.raises(ValueError):I.validate(model)


def test_win_offers_and_response_choices_remain_with_native_policy():
    I,data,text,digest,legal,_=fixture()
    model=I.fit(data,reference_json=text,reference_sha256=digest)
    def forbidden(*args):raise AssertionError('A win or response was scored by an own-turn model')
    actor=I.IncumbentImprovementPolicy(lambda p,a:a[0],model,hero=0,features=forbidden)
    for stage,menu in [('discard',[dict(type='zimo'),*legal]),
                       ('response',[dict(type='peng',tile=0),dict(type='guo')]),
                       ('hu_response',[dict(type='hu'),dict(type='guo')])]:
        assert actor(dict(state=dict(my_index=0,stage=stage,is_my_turn=stage=='discard')),menu)==menu[0]

import copy
import importlib.util
from pathlib import Path

import pytest

from training.frozen_incumbent_policy import FrozenIncumbentPolicy


def model_and_vectors():
    from training import evening_action_model as ridge
    spec=importlib.util.spec_from_file_location('incumbent_fixture',Path(__file__).with_name('test_evening_action_model.py'))
    fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
    rows=fixture.rows();model=ridge.fit(rows,l2=1.)
    legal=[r['action'] for r in rows[:2]]
    features=lambda public,action:next(r['x'] for r in rows[:2] if r['action']==action)
    return model,legal,features


def test_incumbent_only_controls_its_hero_and_keeps_peers_native():
    model,legal,features=model_and_vectors()
    actor=FrozenIncumbentPolicy(lambda public,actions:legal[1],model,hero=0,features=features)
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    assert actor(public,legal)==legal[0]
    public['state']['my_index']=1
    assert actor(public,legal)==legal[1]


def test_hu_zimo_and_response_menus_keep_native_policy():
    model,legal,_=model_and_vectors()
    def forbidden(*args):raise AssertionError('Ineligible win/response was scored')
    native=lambda public,actions:actions[0]
    actor=FrozenIncumbentPolicy(native,model,hero=0,features=forbidden)
    for stage,actions in [('discard',[dict(type='zimo'),*legal]),('hu_response',[dict(type='hu'),dict(type='guo')]),('response',[dict(type='peng',tile=0),dict(type='guo')])]:
        public=dict(state=dict(my_index=0,stage=stage,is_my_turn=stage=='discard'))
        assert actor(public,actions)==actions[0]


def test_model_input_mutation_does_not_change_frozen_incumbent():
    model,legal,features=model_and_vectors()
    original=copy.deepcopy(model)
    actor=FrozenIncumbentPolicy(lambda public,actions:legal[1],model,hero=0,features=features)
    model['weights']=[0.]*len(model['weights'])
    assert actor(dict(state=dict(my_index=0,stage='discard',is_my_turn=True)),legal)==legal[0]
    assert actor.model_copy()==original


@pytest.mark.parametrize('seat',[True,-1,4,None])
def test_invalid_hero_is_rejected(seat):
    model,_,_=model_and_vectors()
    with pytest.raises(ValueError):FrozenIncumbentPolicy(lambda a,b:b[0],model,hero=seat)


def test_native_illegal_action_is_rejected_before_any_cash_comparison():
    model,legal,features=model_and_vectors()
    actor=FrozenIncumbentPolicy(lambda public,actions:dict(type='discard',tile=8),model,hero=0,features=features)
    with pytest.raises(ValueError):actor(dict(state=dict(my_index=0,stage='discard',is_my_turn=True)),legal)

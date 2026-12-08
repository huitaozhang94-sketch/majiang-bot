import importlib.util
from pathlib import Path

import pytest


def collector():
    path=Path(__file__).parents[1]/'diagnostics/20261118-incumbent-iteration/collect.py'
    spec=importlib.util.spec_from_file_location('incumbent_collector_test',path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def test_opponent_kong_never_becomes_a_hero_training_root():
    m=collector();legal=[dict(type='gang',tile=1,kind='bu'),dict(type='discard',tile=5)]
    public=dict(state=dict(stage='discard',is_my_turn=True,my_index=1,remaining_tiles=40))
    assert m.candidate(public,legal,hero=0,seen=set()) is None
    public['state']['my_index']=0
    root=m.candidate(public,legal,hero=0,seen=set())
    assert root['actor']==0 and root['pool']==legal and root['kind']=='own_kong'
    assert m.candidate(public,legal,hero=0,seen={tuple(root['slot'])}) is None


def test_collector_never_labels_a_win_offer_as_a_discard_root():
    m=collector();public=dict(state=dict(stage='discard',is_my_turn=True,my_index=0,remaining_tiles=40))
    assert m.candidate(public,[dict(type='zimo'),dict(type='discard',tile=1)],hero=0,seen=set()) is None


def test_resume_requires_complete_prefix_without_holes_or_unregistered_hands():
    m=collector();schedule=[(11,0,'train'),(12,1,'train'),(21,0,'calibration')]
    m.check_prefix(['11.json','12.json'],schedule)
    with pytest.raises(ValueError):m.check_prefix(['12.json'],schedule)
    with pytest.raises(ValueError):m.check_prefix(['11.json','21.json'],schedule)
    with pytest.raises(ValueError):m.check_prefix(['11.json','12.json','22.json'],schedule)


def test_residual_anchor_must_be_incumbent_choice_instead_of_native_choice():
    m=collector()
    fixture=m.module('incumbent_collector_fixture',Path(__file__).with_name('test_frozen_incumbent_policy.py'))
    model,legal,features=fixture.model_and_vectors()
    public=dict(state=dict(stage='discard',is_my_turn=True,my_index=0))
    m.check_baseline_choice(model,public,legal,legal[1],legal[0],hero=0,features=features)
    with pytest.raises(ValueError):m.check_baseline_choice(model,public,legal,legal[1],legal[1],hero=0,features=features)


def test_smoke_never_consumes_preregistered_episode_seeds_or_changes_protocol():
    import copy
    m=collector()
    registered=dict(phases=dict(warm=[909600,909601,909602,909603],train=[909000],heldout=[909300]))
    before=copy.deepcopy(registered)
    actual=m.warm_plan(registered,smoke=True)
    exposed=set(seed for values in registered['phases'].values() for seed in values)
    assert not exposed.intersection(actual['phases']['warm'])
    assert actual['phases']['warm']==list(range(898300,898304))
    assert registered==before
    assert m.warm_plan(registered,smoke=False)==registered

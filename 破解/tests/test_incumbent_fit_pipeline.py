import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_incumbent_cash_improvement import fixture
from test_evening_action_model import rows


def fitter():
    p=Path(__file__).parents[1]/'diagnostics/20261118-incumbent-iteration/fit_models.py'
    spec=importlib.util.spec_from_file_location('incumbent_fitter_test',p)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def dataset(F):
    I,_,text,digest,legal,_=fixture()
    data=rows(hands=80)
    for row in data:
        row.update(baseline=row['action']==legal[0],reference_model_sha256=digest,
                   continuation_policy=I.POLICY,baseline_for_labels=I.POLICY)
        row['world_cash']=[0,1,2] if row['baseline'] else [8,9,10]
    driver=F.collector().runtime()['driver']
    source=dict(files={});source['source_sha256']=driver.digest(source)
    return dict(rows=dict(train=[r for r in data if int(r['hand_id'])<64],
                          calibration=[r for r in data if int(r['hand_id'])>=64]),
        hands=dict(train=[str(i) for i in range(64)],calibration=[str(i) for i in range(64,80)]),
        reference_json=text,reference_sha256=digest,source=source,
        provenance=dict(mode='formal',source_files={},input_files={}))


def test_formal_fitting_rejects_an_incomplete_cohort_before_creating_output(tmp_path,monkeypatch):
    F=fitter();data=dataset(F);data['hands']['train'].pop()
    driver=F.collector().runtime()['driver']
    monkeypatch.setattr(F,'collector',lambda:SimpleNamespace(runtime=lambda:dict(driver=driver)))
    monkeypatch.setattr(F,'HERE',tmp_path)
    with pytest.raises(ValueError,match='cohort'):F.fit_dataset(data)
    assert not (tmp_path/'fit').exists()


def test_calibration_returns_never_change_training_weights_folds_or_selection(tmp_path,monkeypatch):
    F=fitter();data=dataset(F);driver=F.collector().runtime()['driver']
    monkeypatch.setattr(F,'collector',lambda:SimpleNamespace(runtime=lambda:dict(driver=driver)))
    monkeypatch.setattr(F,'HERE',tmp_path/'first')
    first=F.fit_dataset(data)
    second_data=copy.deepcopy(data)
    for row in second_data['rows']['calibration']:row['world_cash']=[-1000*v for v in row['world_cash']]
    monkeypatch.setattr(F,'HERE',tmp_path/'second')
    second=F.fit_dataset(second_data)
    assert first['selected']==second['selected'] and first['hand_folds']==second['hand_folds']
    for name in first['models']:
        before=driver.load(tmp_path/'first/fit/formal'/first['models'][name]['path'])
        after=driver.load(tmp_path/'second/fit/formal'/second['models'][name]['path'])
        assert before['weights']==after['weights']
        assert set(before['training_hand_ids'])==set(data['hands']['train'])
        oof=driver.load(tmp_path/'first/fit/formal/oof'/f'{name}.json')
        for fold in oof['folds']:
            assert not set(fold['training_hand_ids']).intersection(fold['validation_hand_ids'])
            assert not set(data['hands']['calibration']).intersection(fold['training_hand_ids']+fold['validation_hand_ids'])
        assert first['oof'][name]==second['oof'][name]


def test_selection_requires_both_fixed_training_candidates_and_breaks_ties_deterministically():
    F=fitter();oof={name:dict(mean_root_cash_delta=0.) for name in ('l2-30','l2-300')}
    assert F.select(oof)=='l2-30'
    oof['l2-300']['mean_root_cash_delta']=1
    assert F.select(oof)=='l2-300'
    del oof['l2-30']
    with pytest.raises(ValueError):F.select(oof)

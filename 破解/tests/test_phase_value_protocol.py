"""Whole-hand splits and an early gate must protect root-calibration evidence."""
import importlib.util
from pathlib import Path
import pytest


def module():
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-phase-balanced-targets/train_phase.py'
    spec=importlib.util.spec_from_file_location('phase_value_protocol_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_registered_candidates_and_cohorts_are_fixed(tmp_path,monkeypatch):
    m=module();monkeypatch.setattr(m,'OUT',tmp_path/'registered')
    monkeypatch.setattr(m.C,'register',lambda:{'source':'unit-test-no-collector-mutation'})
    _,p=m.register()
    assert p['train']==list(range(776000,776096)) and p['calibration']==list(range(776096,776128))
    assert [v['name'] for v in p['candidates']]==['ridge1000','ridge100','boost2','boost3']
    fold=m.make_folds(p['train'])
    assert len(fold)==96 and set(fold.values())=={0,1,2,3}
    assert fold==m.make_folds(p['train'])


@pytest.mark.parametrize('mse,null,delta,expected',[(1.,2.,1.,True),(2.,2.,1.,False),(1.,2.,0.,False),(1.,2.,-1.,False)])
def test_calibration_gate_requires_both_prediction_and_root_return(mse,null,delta,expected):
    m=module()
    assert m.training_gate(mse,null,delta) is expected


def test_indirect_feature_dependency_change_changes_protocol_source_identity(monkeypatch):
    m=module();before=m.source_files();original=m.sha
    monkeypatch.setattr(m,'sha',lambda path:'changed-dependency' if str(path).replace('\\','/').endswith('/training/terminal_features.py') else original(path))
    after=m.source_files()
    assert 'training/terminal_features.py' in before
    assert before!=after and after['training/terminal_features.py']=='changed-dependency'

import importlib.util
from pathlib import Path


def test_new_trial_declares_failed_calibration_and_fresh_whole_policy_requirement(tmp_path,monkeypatch):
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-feasible-policy/fit.py'
    spec=importlib.util.spec_from_file_location('feasible_training_protocol_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);monkeypatch.setattr(m,'OUT',tmp_path/'trial')
    _,_,_,p=m.register()
    assert p['exposed_calibration']==list(range(792000,792064))
    assert p['development']==list(range(771000,771048)) and p['heldout']==list(range(772000,772128))
    assert len(p['candidates'])==8 and p['head_l2']==100.
    assert p['prior_policy_failed'] is True and p['fresh_complete_policy_validation_required'] is True
    assert p['absolute_targets']=={'net_per29_gt':100,'hu_rate_min':.8,'dealin_rate_max':.3}

import importlib.util
from pathlib import Path


def test_event_trial_keeps_exposed_cases_and_never_silently_changes_validation(tmp_path,monkeypatch):
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-event-policy/train.py'
    spec=importlib.util.spec_from_file_location('event_trial_protocol_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);monkeypatch.setattr(m,'OUT',tmp_path/'trial')
    *_,p=m.register()
    assert p['exposed_calibration']==list(range(792000,792064))
    assert p['development']==list(range(771000,771048)) and p['heldout']==list(range(772000,772128))
    assert len(p['candidates'])==16 and {c['architecture']['max_depth'] for c in p['candidates']}=={2,3}
    assert 'training/full_action_boost.py' in p['sources'] and p['prior_guard_rejected']
    assert p['absolute_targets']=={'net_per29_gt':100,'hu_rate_min':.8,'dealin_rate_max':.3}

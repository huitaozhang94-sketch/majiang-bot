import importlib.util
from pathlib import Path


def test_scoped_protocol_keeps_full_goal_and_unscored_calibration(tmp_path,monkeypatch):
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-independent-native-targets/train_scoped.py'
    spec=importlib.util.spec_from_file_location('scoped_training_protocol_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);monkeypatch.setattr(m,'OUT',tmp_path/'registered')
    _,_,p=m.register()
    assert p['train']==list(range(790000,790320)) and p['calibration']==list(range(792000,792064))
    assert len(p['candidates'])==12 and all('ron_offer' not in kinds for kinds in p['scopes'].values())
    assert p['full_goal_unchanged'] and p['production_enabled'] is False
    assert 'training/joint_scoped_policy.py' in p['sources']

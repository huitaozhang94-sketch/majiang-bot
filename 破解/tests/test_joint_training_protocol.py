import importlib.util
from pathlib import Path


def loader():
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-independent-native-targets/train_joint.py'
    spec=importlib.util.spec_from_file_location('joint_training_protocol_test',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_joint_protocol_keeps_whole_deal_cohorts_and_both_feature_dependencies(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path/'registered')
    _,p=m.register()
    assert p['train']==list(range(790000,790320)) and p['calibration']==list(range(792000,792064))
    assert not set(p['train'])&set(p['calibration'])
    assert all(list(m.folds(p['train']).values()).count(k)==80 for k in range(4))
    assert {'training/terminal_features.py','training/full_action_features.py','training/joint_action_features.py',
        'training/joint_baseline_residual.py'}<=set(p['sources'])


def test_joint_selection_rejects_lost_hu_or_added_dealin_and_zero_net():
    m=loader();good={'root_net_delta':1.,'root_hu_delta':0.,'root_fire_delta':0.}
    assert m.eligible(1.,2.,good)
    for change in [{'root_net_delta':0.},{'root_hu_delta':-.01},{'root_fire_delta':.01}]:
        assert not m.eligible(1.,2.,dict(good,**change))
    assert not m.eligible(2.,2.,good)

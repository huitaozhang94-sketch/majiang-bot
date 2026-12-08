import importlib.util
from pathlib import Path


def loader():
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-independent-native-targets/train_multiobjective.py'
    spec=importlib.util.spec_from_file_location('multiobjective_training_protocol_test',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_multiobjective_gate_requires_cash_hu_and_dealin_evidence_together():
    m=loader();metrics={key:value for head in ('cash','hu','fire') for key,value in [(head+'_pair_mse',1.),(head+'_zero_mse',2.)]}
    cohort={'root_net_delta':1.,'root_hu_delta':0.,'root_fire_delta':0.}
    assert m.eligible(metrics,cohort)
    for head in ('cash','hu','fire'):
        assert not m.eligible(dict(metrics,**{head+'_pair_mse':2.}),cohort)
    for change in [{'root_net_delta':0.},{'root_hu_delta':-.01},{'root_fire_delta':.01}]:
        assert not m.eligible(metrics,dict(cohort,**change))


def test_multiobjective_registration_retains_exact_cache_and_unseen_calibration(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path/'registered')
    _,p=m.register()
    assert p['train']==list(range(790000,790320)) and p['calibration']==list(range(792000,792064))
    assert len(p['candidates'])==6 and p['event_scores_are_calibrated_probabilities'] is False
    assert p['features_train_sha256']==m.T.sha(m.T.OUT/'features-train.jsonl')
    assert 'training/joint_multiobjective.py' in p['sources']

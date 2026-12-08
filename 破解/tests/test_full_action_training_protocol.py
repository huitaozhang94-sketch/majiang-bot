"""Training configuration must retain disjoint seed lists, not descriptions."""
import importlib.util
import json
from pathlib import Path


def test_registered_calibration_is_an_explicit_disjoint_seed_cohort(tmp_path,monkeypatch):
    script=Path(__file__).resolve().parents[1]/'diagnostics/20261117-full-action-targets-v2/train_full.py'
    spec=importlib.util.spec_from_file_location('full_action_train_protocol_test',script)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    monkeypatch.setattr(module,'OUT',tmp_path/'registered')
    monkeypatch.setattr(module.C,'register',lambda:{'source':'unit-test-no-collector-mutation'})
    _,protocol=module.register()
    assert protocol['train']==list(range(776000,776096))
    assert protocol['calibration']==list(range(776096,776128))
    assert not set(protocol['train'])&set(protocol['calibration'])


def test_failed_training_cv_does_not_consume_calibration(tmp_path,monkeypatch):
    script=Path(__file__).resolve().parents[1]/'diagnostics/20261117-full-action-targets-v2/train_full.py'
    spec=importlib.util.spec_from_file_location('full_action_cv_gate_test',script)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    monkeypatch.setattr(module,'OUT',tmp_path)
    protocol={'train':[1,2,3,4],'calibration':[9,10],'source_files':{},'shuffle_seed':1,'l2_candidates':[10.]}
    (tmp_path/'protocol.json').write_text(json.dumps(protocol),encoding='utf8')
    monkeypatch.setattr(module,'register',lambda:({'source':'unit-only'},protocol))
    monkeypatch.setattr(module.AUDIT,'audit',lambda n:{'complete':True})
    monkeypatch.setattr(module,'code_hashes',lambda:{})
    monkeypatch.setattr(module.C,'verify',lambda source:None)
    monkeypatch.setattr(module,'verify_raw',lambda files:None)
    calls=[]
    def materialize(seeds,source):
        calls.append(list(seeds))
        assert seeds==protocol['train'],'calibration must not be read after failed CV'
        return [{'hand_id':str(seed)} for seed in seeds],{}
    monkeypatch.setattr(module,'materialize',materialize)
    monkeypatch.setattr(module.M,'fit',lambda rows,l2:{})
    monkeypatch.setattr(module.M,'metrics',lambda rows,model:{'centered_mse':2.,'zero_advantage_mse':1.,
        'one_action_then_frozen_policy_root_delta':-1.})
    monkeypatch.setattr(module.sys,'argv',['train_full.py','--phase','train'])
    module.main()
    assert calls==[protocol['train']]
    assert json.loads((tmp_path/'rejection.json').read_text(encoding='utf8'))['calibration_not_run'] is True

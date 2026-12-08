import copy
import importlib.util
import json
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('_test_recorded_mean_fit',ROOT/'diagnostics/20261117-recorded-profile/fit.py')
F=importlib.util.module_from_spec(s);s.loader.exec_module(F)


def test_registered_calibration_is_the_integer_cohort_not_explanation(tmp_path,monkeypatch):
    monkeypatch.setattr(F,'OUT',tmp_path);_,p=F.register()
    assert p['calibration']==list(range(832000,832032))
    assert set(p['calibration']).isdisjoint(p['train'])
    assert isinstance(p['calibration_policy'],str)


def setup_proof(folder,monkeypatch):
    monkeypatch.setattr(F,'OUT',folder);monkeypatch.setattr(F,'check',lambda binding:None)
    p={'producer_source':'source','l2':100.};policy=F.POLICIES[0]
    predictor={'kind':F.M.KIND,'label_semantics':F.M.LABEL,'feature_version':F.M.R.FEATURE_VERSION,
        'feature_names':F.M.R.FEATURE_NAMES,'public_feature_names':F.M.R.PUBLIC_NAMES,'heads':F.M.HEADS,
        'worlds_per_root':3,'baseline_score':0.,'event_scores_are_calibrated_probabilities':False,'l2':100.,
        'weights':[[0.]*len(F.M.R.FEATURE_NAMES) for _ in range(3)]}
    def write(name,data):
        (folder/name).write_text(json.dumps(data),encoding='utf8')
    write('protocol.json',p);write('dataset-binding-64.json',{'audit_sha256':'a'*64})
    metrics={k:v for name in ('cash','hu','fire') for k,v in ((name+'_pair_mse',1.),(name+'_zero_mse',2.))}
    write('cv.json',[{'policy':policy,'metrics':metrics,'cohort':{'root_net_delta':1.,'root_hu_delta':0.,'root_fire_delta':0.},'eligible':True}])
    model={'predictor':predictor,'policy':policy,'protocol_sha256':F.sha(folder/'protocol.json'),
        'training_audit_sha256':'a'*64,'producer_source':'source','profile':F.C.P.PROFILE,'controls':copy.deepcopy(F.C.P.CONTROLS)}
    write('model.json',model)
    proof={'model_sha256':F.sha(folder/'model.json'),'protocol_sha256':F.sha(folder/'protocol.json'),
        'cv_sha256':F.sha(folder/'cv.json'),'training_audit_sha256':'a'*64,'policy':policy}
    write('fit-proof.json',proof)
    return p,model,proof,write


def test_model_gate_accepts_only_its_selected_audited_fit(tmp_path,monkeypatch):
    p,model,proof,write=setup_proof(tmp_path,monkeypatch)
    assert F.qualified_model(p)[1]==proof
    model['controls']['big_hand']['level']=2;write('model.json',model)
    proof['model_sha256']=F.sha(tmp_path/'model.json');write('fit-proof.json',proof)
    with pytest.raises(ValueError,match='proof differs'):F.qualified_model(p)


def test_rejected_experiment_cannot_be_calibrated_even_with_a_model_file(tmp_path,monkeypatch):
    p,model,proof,write=setup_proof(tmp_path,monkeypatch);write('rejection.json',{})
    with pytest.raises(ValueError,match='rejected'):F.qualified_model(p)

import copy
from pathlib import Path
import numpy as np
import pytest
from training.rules import ProfitRulesConfig

DATA=Path(__file__).resolve().parents[1]/'artifacts/rl/public-win-search/q-data-v1/manifest-integrity-bound-v2.json'


def test_public_features_and_anchor_ignore_latent_labels_and_identity():
    from training import semantic_win_q as Q
    from training import real_case_curriculum as C
    case=next(c for c in C.load_cases() if c['case_id']=='f1367fe30b8d591b9c63')
    before=Q.features(case,ProfitRulesConfig());income=Q.known_accept_income(case,ProfitRulesConfig())
    assert income==12
    changed=copy.deepcopy(case);changed.update(case_id='another',hand_id='identity',outcome=99999)
    changed['observation'].update(hands=[[8]*13]*4,wall=[8]*50,future_draws=[8],net_score=9999)
    np.testing.assert_array_equal(before,Q.features(changed,ProfitRulesConfig()))
    assert Q.known_accept_income(changed,ProfitRulesConfig())==12


def test_semantic_q_gradients_and_known_accept_floor():
    from training import semantic_win_q as Q
    rng=np.random.default_rng(1);x=rng.normal(0,.1,(2,Q.STATE_DIM));a=np.array([0,1]);anchor=np.array([.25,.25])
    m=Q.new_model(ProfitRulesConfig(),hidden=4)
    m['params']['V'][:]=.02
    target=np.array([[.3,1,0],[.6,.8,.2]])
    loss,g=Q.loss_gradients(m,x,a,anchor,target)
    eps=1e-5
    for name in m['params']:
        coord=(0,)*m['params'][name].ndim;old=m['params'][name][coord]
        m['params'][name][coord]=old+eps;plus=Q.loss_gradients(m,x,a,anchor,target)[0]
        m['params'][name][coord]=old-eps;minus=Q.loss_gradients(m,x,a,anchor,target)[0]
        m['params'][name][coord]=old
        assert g[name][coord]==pytest.approx((plus-minus)/(2*eps),abs=1e-6),name
    m['params']['c'][0]=-100
    predictions=Q.predict(m,x,a,anchor)
    assert predictions[0,0]>=anchor[0]
    assert predictions[1,0]<0, 'continue net head must remain unclipped'


def test_real_world_labels_are_grouped_before_training_and_round_trip(tmp_path):
    from training import semantic_win_q as Q
    data=Q.load_dataset(DATA)
    assert len(data['roots'])==11
    assert sum(r['split']=='train' for r in data['roots'])==7
    train_groups={r['group'] for r in data['roots'] if r['split']=='train'}
    val_groups={r['group'] for r in data['roots'] if r['split']=='validation'}
    assert not train_groups&val_groups
    broken=copy.deepcopy(data);row=copy.deepcopy(broken['roots'][0]);row['split']='validation';broken['roots'].append(row)
    with pytest.raises(ValueError,match='group.*split'):
        Q.train(broken,epochs=1)
    m=Q.train(data,epochs=5,output=tmp_path/'q.json')
    loaded=Q.load_model(tmp_path/'q.json')
    assert Q.fingerprint(m)==Q.fingerprint(loaded)
    report=Q.evaluate(loaded,data)
    assert report['validation']['roots']==4 and report['validation']['hidden_worlds']==64
    assert report['recommendation'] is None and report['final_test73_touched'] is False
    assert report['validation']['conditional_root_metrics_not_whole_round_verification'] is True


def test_income_threshold_baseline_is_fit_only_on_train_roots():
    from training import semantic_win_q as Q
    data=Q.load_dataset(DATA);m=Q.train(data,epochs=1);report=Q.evaluate(m,data)
    baseline=report['simple_baselines']
    assert baseline['income_threshold']['train_fitted_threshold']==2
    assert baseline['constant_continue']['train_fitted_continue_net']==pytest.approx(27/7)
    assert baseline['income_threshold']['validation']['mean_delta_vs_accept']==pytest.approx(-.3125)
    assert baseline['constant_continue']['validation']['mean_delta_vs_accept']==pytest.approx(-.3125)


def test_rms_training_keeps_conditioned_public_state_distinctions():
    from training import semantic_win_q as Q
    data=Q.load_dataset(DATA);m=Q.train(data,epochs=200)
    roots=[r for r in data['roots'] if r['split']=='train']
    x=np.stack([r['state'] for r in roots]);anchor=np.asarray([r['anchor'] for r in roots])
    pred=Q.predict(m,x,np.ones(len(roots),dtype=int),anchor)
    assert float((pred[:,0]*32).std())>.5, 'conditioned means collapsed to a constant'
    report=Q.evaluate(m,data,validation_role='development_reused')
    assert report['validation']['evaluation_role']=='development_reused'
    assert report['validation']['fresh_validation_claim'] is False


@pytest.mark.parametrize('mutation',['role','identity','pairing'])
def test_loader_binds_plan_records_packets_and_paired_worlds(tmp_path,mutation):
    import hashlib,json
    from training import semantic_win_q as Q
    manifest=json.loads(DATA.read_text(encoding='utf8'))
    original_plan=Path(manifest['precommit_plan']['path'])
    plan=tmp_path/'plan.json';plan.write_bytes(original_plan.read_bytes())
    manifest['precommit_plan']={'path':str(plan),'sha256':hashlib.sha256(plan.read_bytes()).hexdigest()}
    for i,record in enumerate(manifest['records']):
        body=Path(record['path']).read_bytes();packet=json.loads(body)
        if i==0:
            if mutation=='role':packet['public_root']['split']='validation'
            if mutation=='identity':packet['public_root']['case_id']='different-case'
            if mutation=='pairing':packet['samples'][0]['decline']['initial_world_fingerprint']='0'*64
        label=tmp_path/f'label-{i}.json';label.write_text(json.dumps(packet),encoding='utf8')
        record['path']=str(label);record['file_sha256']=hashlib.sha256(label.read_bytes()).hexdigest()
    file=tmp_path/'manifest.json';file.write_text(json.dumps(manifest),encoding='utf8')
    with pytest.raises(ValueError,match='plan|identity|role|paired'):
        Q.load_dataset(file)

"""Discard Q must learn public root means without world/identity leakage."""
import copy
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from training import public_discard_q as Q,real_case_curriculum as C
from training.rules import ProfitRulesConfig

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'artifacts/rl/public-win-search/discard-data-v2/manifest.json'


def case():
    for line in (C.DEFAULT_DATA/'training_observations.jsonl').open(encoding='utf8'):
        if 'ed842ee861bade6b0bb6' in line:
            c=json.loads(line);c.update(group_id='F01',split='train')
            c['observation']={k:c['observation'][k] for k in C.PUBLIC_FIELDS if k in c['observation']}
            return c
    raise AssertionError('missing frozen training fixture')


def test_public_state_action_features_ignore_labels_identity_and_latent_inputs():
    c=case();rule=ProfitRulesConfig();baseline={'type':'discard','tile':18}
    before=Q.features(c,{'type':'discard','tile':18},baseline,rule)
    changed=copy.deepcopy(c);changed.update(case_id='different',hand_id='private',group_id='outcome',samples=[{'net_score':9999}],paired_estimates={'x':1})
    changed['observation'].update(hands=[[8]*13]*4,wall=[8]*50,future_draws=[8],net_score=9999,teacher_analysis={'future_score':1})
    after=Q.features(changed,{'type':'discard','tile':18},baseline,rule)
    np.testing.assert_array_equal(before[0],after[0]);np.testing.assert_array_equal(before[1],after[1])
    a=Q.features(c,{'type':'discard','tile':0},baseline,rule)
    assert np.max(np.abs(before[1]-a[1]))>0


def test_rms_three_head_gradient_matches_finite_difference_with_root_weights():
    rng=np.random.default_rng(3);x=rng.normal(0,.1,(3,Q.STATE_DIM));a=rng.normal(0,.1,(3,Q.ACTION_DIM))
    m=Q.new_model(ProfitRulesConfig(),hidden=4);m['params']['V'][:]=.04
    target=np.array([[.2,1,0],[-.4,.25,.75],[.6,.8,.2]]);weights=np.array([.5,.25,.25])
    loss,g=Q.loss_gradients(m,x,a,target,weights)
    assert np.isfinite(loss)
    for name in m['params']:
        coord=(0,)*m['params'][name].ndim;old=m['params'][name][coord];eps=1e-5
        m['params'][name][coord]=old+eps;plus=Q.loss_gradients(m,x,a,target,weights)[0]
        m['params'][name][coord]=old-eps;minus=Q.loss_gradients(m,x,a,target,weights)[0]
        m['params'][name][coord]=old
        assert g[name][coord]==pytest.approx((plus-minus)/(2*eps),abs=1e-6),name


def toy_data():
    c=case();c['case_id']='single';c['hand_id']='hand-a';c['group_id']='F01'
    d=copy.deepcopy(c);d.update(case_id='multi',hand_id='hand-b')
    roots=[]
    for root,actions,target,worlds in ((c,[18],[[.1,1,0]],16),(d,[18,0],[[0,0,1],[.5,1,0]],160)):
        f=[Q.features(root,{'type':'discard','tile':t},{'type':'discard','tile':18},ProfitRulesConfig()) for t in actions]
        roots.append({'case':root,'split':'train','group_id':'F01','hand_id':root['hand_id'],
                      'state':f[0][0],'action_features':np.stack([a for _,a in f]),'actions':actions,'baseline_index':0,
                      'target':np.array(target),'world_targets':np.tile(np.array(target)[None,:,:],(worlds,1,1)),
                      'worlds':worlds,'file_sha256':'test','path':'synthetic'})
    return {'roots':roots,'rules':ProfitRulesConfig().to_dict(),'contract':['frozen-pi',ProfitRulesConfig().fingerprint()],
            'manifest_sha256':'synthetic','selection_precommitted':True}


def test_training_weights_roots_equally_not_actions_or_world_repetitions():
    data=toy_data();x,a,target,weights=Q.training_arrays(data['roots'])
    np.testing.assert_array_equal(weights,[.5,.25,.25])
    changed=copy.deepcopy(data);changed['roots'][1]['worlds']=1600
    changed['roots'][1]['world_targets']=np.tile(changed['roots'][1]['target'][None,:,:],(1600,1,1))
    again=Q.training_arrays(changed['roots'])
    for left,right in zip((x,a,target,weights),again):np.testing.assert_array_equal(left,right)


@pytest.mark.parametrize('kind',['session','hand'])
def test_training_rejects_entire_session_or_hand_crossing_split(kind):
    data=toy_data();row=copy.deepcopy(data['roots'][0]);row['split']='validation'
    row['case']['split']='validation';row['case']['case_id']='validation'
    if kind=='session':row['hand_id']='another-hand';row['case']['hand_id']='another-hand'
    else:row['group_id']='F03';row['case']['group_id']='F03'
    data['roots'].append(row)
    with pytest.raises(ValueError,match='split|leak'):Q.train(data,epochs=1)


def test_rms_forward_preserves_state_and_action_distinctions_at_large_weights():
    data=toy_data();x,a,_,_=Q.training_arrays(data['roots']);m=Q.new_model(ProfitRulesConfig(),hidden=8)
    m['params']['W']*=1000;m['params']['V'][:]=np.arange(24).reshape(8,3)/100
    pred,_,h,_=Q._forward(m,x,a)
    assert float(np.mean(np.abs(h)>.99))<.2
    assert np.max(np.abs(pred[1]-pred[2]))>1e-6
    changed=x.copy();changed[0,0]+=.2
    assert np.max(np.abs(Q.predict(m,changed,a)[0]-pred[0]))>1e-8


def test_fit_load_and_single_action_roots_are_value_only(tmp_path):
    data=toy_data();m=Q.train(data,epochs=80,hidden=8,output=tmp_path/'q.json')
    assert m['training']['final_loss']<m['training']['initial_loss']
    loaded=Q.load_model(tmp_path/'q.json');assert Q.fingerprint(loaded)==Q.fingerprint(m)
    report=Q.evaluate(loaded,data)
    assert report['train']['roots']==2 and report['train']['comparison_roots']==1
    assert report['train']['single_action_value_only_roots']==1
    assert report['whole_round_goals_verified'] is False and report['recommendation'] is None
    assert report['selection']['lambda_hu']==1 and report['selection']['lambda_dealin']==1
    assert report['targets']=={'hu_rate':.8,'dealin_rate':.3}


def test_fixed_weighted_selection_and_net_only_diagnostic_are_distinct():
    pred=np.array([[.5,0,.5],[.3,1,0]])
    assert Q.select_index(pred,lambda_hu=1,lambda_dealin=1)==1
    assert Q.select_index(pred,lambda_hu=1,lambda_dealin=1,net_only=True)==0


def test_real_dataset_is_frozen_public_inputs_with_only_root_mean_labels():
    data=Q.load_dataset(DATA)
    assert len(data['roots'])==26 and {r['split'] for r in data['roots']}=={'train'}
    assert len({r['hand_id'] for r in data['roots']})==14
    assert sum(r['worlds'] for r in data['roots'])==416
    assert sum(len(r['actions'])>1 for r in data['roots'])==18
    assert sum(len(r['actions'])==1 for r in data['roots'])==8
    for r in data['roots']:
        assert r['target'].shape==(len(r['actions']),3)
        np.testing.assert_allclose(r['target'],r['world_targets'].mean(axis=0))


def test_loaded_model_rejects_tampered_parameters(tmp_path):
    m=Q.train(toy_data(),epochs=2,output=tmp_path/'q.json')
    raw=json.loads((tmp_path/'q.json').read_text('utf8'));raw['params']['c'][0]+=1
    (tmp_path/'bad.json').write_text(json.dumps(raw),'utf8')
    with pytest.raises(ValueError,match='fingerprint'):Q.load_model(tmp_path/'bad.json')

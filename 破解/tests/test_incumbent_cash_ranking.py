import copy
import importlib

import numpy as np
import pytest

from test_incumbent_cash_improvement import fixture


def ranker():
    assert importlib.util.find_spec('training.incumbent_cash_ranking') is not None, 'cash-cost ranker is missing'
    return importlib.import_module('training.incumbent_cash_ranking')


def fit(R,data,text,digest,l2=3):
    return R.fit(data,reference_json=text,reference_sha256=digest,l2=l2)


def test_large_cash_loss_outweighs_more_frequent_small_wins():
    R=ranker();_,data,text,digest,_,_=fixture()
    for row in data:
        row['world_cash']=[0]*3 if row['baseline'] else [1 if row['hand_id']!='3' else -20]*3
    before=copy.deepcopy(data);model=fit(R,data,text,digest)
    scores=R.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=0)
    assert scores[0]==0 and scores[1]<0
    assert R.selected_index(scores,0)==0 and data==before
    assert model['score_semantics']=='ranking_logits_not_cash_or_probabilities'
    assert model['optimizer']['converged'] is True


def test_matched_slot_cash_sizes_matter_more_than_win_vote():
    R=ranker();_,data,text,digest,_,_=fixture()
    for row in data:row['world_cash']=[0]*3 if row['baseline'] else [30,-2,-2]
    model=fit(R,data,text,digest)
    assert R.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=0)[1]>0


def test_pair_weights_balance_hands_and_roots():
    R=ranker();_,data,_,digest,_,_=fixture()
    _,positive,negative,weight,keys=R.pair_arrays(data,digest)
    totals=[sum(w for w,key in zip(weight,keys) if key[0]==str(hand)) for hand in range(4)]
    assert totals==pytest.approx([totals[0]]*4)
    assert np.all(positive==8) and np.all(negative==0)


def test_numerical_gradient_hessian_and_cash_shift_invariance():
    R=ranker();_,data,text,digest,_,_=fixture()
    x,p,n,w,_=R.pair_arrays(data,digest)
    theta=np.linspace(-.01,.01,x.shape[1]);direction=np.cos(np.arange(len(theta)))
    loss,g,h=R.loss_derivatives(theta,x,p,n,w,3.)
    eps=1e-5
    plus,gp,_=R.loss_derivatives(theta+eps*direction,x,p,n,w,3.)
    minus,gm,_=R.loss_derivatives(theta-eps*direction,x,p,n,w,3.)
    assert (plus-minus)/(2*eps)==pytest.approx(g@direction,rel=1e-6)
    assert (gp-gm)/(2*eps)==pytest.approx(h@direction,rel=1e-6,abs=1e-7)
    shifted=copy.deepcopy(data)
    for row in shifted:row['world_cash']=[v+1000+i for i,v in enumerate(row['world_cash'])]
    assert fit(R,shifted,text,digest)['weights']==fit(R,data,text,digest)['weights']


def test_distinct_kind_rejects_legacy_loaders_and_tampering():
    R=ranker();I,data,text,digest,_,_=fixture()
    from training import evening_action_model as M
    model=fit(R,data,text,digest)
    with pytest.raises(ValueError):M._coefficients(model)
    with pytest.raises(ValueError):I.validate(model)
    for field,value in [('reference_model_json',text+' '),('score_semantics','cash'),('room_rules_sha256','other'),('weights',[float('nan')]*len(model['weights']))]:
        bad=copy.deepcopy(model);bad[field]=value
        with pytest.raises(ValueError):R.validate(bad)


@pytest.mark.parametrize('mutation',['incomplete','worlds','policy','reference'])
def test_incomplete_or_different_actor_data_rejected(mutation):
    R=ranker();_,data,text,digest,_,_=fixture()
    if mutation=='incomplete':data.pop()
    elif mutation=='worlds':data[0]['world_ids'].reverse()
    elif mutation=='policy':data[0]['continuation_policy']='native1'
    else:data[0]['reference_model_sha256']='0'*64
    with pytest.raises(ValueError):fit(R,data,text,digest)


def test_zero_cost_and_out_of_scope_actions_preserve_incumbent_or_native():
    R=ranker();_,data,text,digest,legal,features=fixture()
    for row in data:row['world_cash']=[0]*3
    model=fit(R,data,text,digest)
    actor=R.IncumbentImprovementPolicy(lambda p,a:a[-1],model,hero=0,features=features)
    model['weights'][0]=1000
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    assert actor(public,legal)==legal[0]
    for stage,menu in [('discard',[dict(type='zimo'),*legal]),('response',[dict(type='peng',tile=0),dict(type='guo')])]:
        public['state']['stage']=stage
        assert actor(public,menu)==menu[-1]


def test_training_only_selection_can_retain_incumbent():
    path='diagnostics/20261118-incumbent-ranking/fit_ranking.py'
    from pathlib import Path
    assert Path(path).exists(),'ranking fit driver is missing'
    spec=importlib.util.spec_from_file_location('test_cash_rank_fit',path)
    F=importlib.util.module_from_spec(spec);spec.loader.exec_module(F)
    scores={f'l2-{v}':dict(mean_root_cash_delta=-1) for v in (3,30,300)}
    assert F.select(scores)=='retained-incumbent'
    scores['l2-3']['mean_root_cash_delta']=0
    assert F.select(scores)=='retained-incumbent'
    scores['l2-300']['mean_root_cash_delta']=.2
    assert F.select(scores)=='l2-300'
    with pytest.raises(ValueError):F.select({'l2-3':dict(mean_root_cash_delta=100)})


def test_three_action_pool_includes_candidate_pairs_and_is_order_invariant():
    R=ranker();_,data,text,digest,_,_=fixture()
    from training import evening_action_model as M
    first=data[:2];third=copy.deepcopy(first[1])
    third.update(action=dict(type='discard',tile=2),world_cash=[20,21,22])
    third['x'][1]=.25
    pool=[row['action'] for row in [*first,third]]
    data=[*first,third]
    for row in data:row.update(legal_actions=pool,pool_size=3,pool_sha256=M.pool_digest(pool))
    x,p,n,w,_=R.pair_arrays(data,digest)
    assert len(x)==3 and sorted(p.tolist())==[8,12,20]
    assert np.all(n==0)
    model=fit(R,data,text,digest)
    reverse=fit(R,list(reversed(data)),text,digest)
    assert model['weights']==pytest.approx(reverse['weights'],abs=1e-12)


def test_summary_uses_real_cash_instead_of_treating_logits_as_points():
    path='diagnostics/20261118-incumbent-ranking/fit_ranking.py'
    spec=importlib.util.spec_from_file_location('test_cash_rank_summary',path)
    F=importlib.util.module_from_spec(spec);spec.loader.exec_module(F)
    R=ranker();_,data,text,digest,_,_=fixture()
    scored=F.score_rows(data,fit(R,data,text,digest))
    assert all('predicted_cash_delta' not in row for row in scored)
    metrics=F.summarize(scored)
    assert metrics['mean_root_cash_delta']==8 and metrics['changed_root_fraction']==1
    assert 'paired_cash_mse' not in metrics and 'normalized_29_net' not in metrics


def test_auditor_rejects_changed_weights_and_whole_hand_membership():
    path='diagnostics/20261118-incumbent-ranking/audit_ranking.py'
    from pathlib import Path
    assert Path(path).exists(),'independent ranking refit auditor is missing'
    spec=importlib.util.spec_from_file_location('test_cash_rank_audit',path)
    A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A)
    R=ranker();_,data,text,digest,_,_=fixture()
    params=dict(reference_json=text,reference_sha256=digest,l2=3)
    hands=sorted({r['hand_id'] for r in data});provenance=dict(mode='formal')
    model=fit(R,data,text,digest)
    model.update(training_hand_ids=hands,training_provenance=provenance,fitting_mode='formal')
    assert A.verify_model(model,data,params,hands,provenance)
    changed=copy.deepcopy(model);changed['weights'][0]+=.1
    with pytest.raises(ValueError):A.verify_model(changed,data,params,hands,provenance)
    changed=copy.deepcopy(model);changed['training_hand_ids']=hands[:-1]
    with pytest.raises(ValueError):A.verify_model(changed,data,params,hands,provenance)
    assert A.verify_model(model,data,params,hands,provenance)
    for field,value in [('training_hand_ids',hands[:-1]),('weights',[0]*len(model['weights']))]:
        bad=copy.deepcopy(model);bad[field]=value
        with pytest.raises(ValueError):A.verify_model(bad,data,params,hands,provenance)

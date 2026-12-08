import copy
import numpy as np
import pytest
from training.environment import BloodBattleEnv
from training.rules import ProfitRulesConfig


def fixture():
    from training import profit_policy as P
    obs=BloodBattleEnv(123,rules=ProfitRulesConfig()).observe()
    obs['state'].update(stage='hu_response',win_offer={'kind':'hu','payment_per_payer':2,'payers':1,'total_income':2})
    return P,P.new_model(ProfitRulesConfig()),obs,[{'type':'hu'},{'type':'guo'}]


def test_win_and_pass_have_positive_support_and_hidden_state_cannot_change_probabilities():
    P,m,obs,actions=fixture()
    p,values,r=P.distribution(m,obs,actions,0)
    assert 0<p[1]<1 and p[0]>p[1]
    assert values.tolist()==[0.,.5,.5]
    changed=copy.deepcopy(obs);changed['state'].update(hands=[[2]*13]*4,wall=[2]*55,future_draws=[2])
    np.testing.assert_array_equal(p,P.distribution(m,changed,actions,0)[0])
    assert r['allowed'].tolist()==[True,True]


def test_better_net_profit_changes_win_pass_choice_independently_of_event_labels():
    P,m,obs,actions=fixture();p0=P.distribution(m,obs,actions,0)[0]
    m['constraints'].update(hu_weight=0.,dealin_weight=0.)
    for _ in range(25):
        _,_,good=P.distribution(m,obs,actions,0);good['chosen']=1
        _,_,bad=P.distribution(m,obs,actions,0);bad['chosen']=0
        P.update(m,[([good],64.,1,0),([bad],0.,1,0)],.02)
    p1=P.distribution(m,obs,actions,0)[0]
    assert p1[1]>p0[1] and int(p1.argmax())==1


def test_profit_gradient_matches_finite_differences_for_actor_and_three_heads():
    P,m,obs,actions=fixture();m['params']['actor_out'][:]=.05;m['params']['value_out'][:]=.03
    _,_,r=P.distribution(m,obs,actions,0);r['chosen']=1
    grads=P.gradients(m,[([r],64.,1,0)]);eps=1e-5
    advantage=(2-r['value'][0])+m['constraints']['hu_weight']*(1-r['value'][1])-m['constraints']['dealin_weight']*(0-r['value'][2])
    for name in m['params']:
        coord=(0,)*m['params'][name].ndim
        if name in ('actor_state','value_state'):coord=(int(np.flatnonzero(r['state'])[0]),0)
        if name=='actor_action':coord=(int(np.ptp(r['actions'],axis=0).argmax()),0)
        old=m['params'][name][coord]
        def loss(w):
            m['params'][name][coord]=w
            p,v,_=P.distribution(m,obs,actions,0)
            return -advantage*np.log(p[1])+.5*(v[0]-2)**2-np.log(v[1])-np.log(1-v[2])
        numeric=(loss(old+eps)-loss(old-eps))/(2*eps);m['params'][name][coord]=old
        assert grads[name][coord]==pytest.approx(numeric,abs=1e-6),name


def test_model_roundtrip_fingerprints_rules_and_preserves_adam(tmp_path):
    P,m,obs,actions=fixture();_,_,r=P.distribution(m,obs,actions,0);r['chosen']=1
    P.update(m,[([r],32.,1,0)],.01)
    path=tmp_path/'m.json';P.save_model(m,path)
    loaded=P.load_model(path,ProfitRulesConfig().fingerprint())
    assert P.fingerprint(loaded)==P.fingerprint(m)
    with pytest.raises(ValueError):P.load_model(path,ProfitRulesConfig(passed_win='until_draw').fingerprint())


def test_default_scope_only_changes_win_decisions_and_duals_use_complete_games():
    from training import profit_policy as P
    m=P.new_model(ProfitRulesConfig());env=BloodBattleEnv(3,rules=ProfitRulesConfig())
    actions=env.legal_actions();p,_,_=P.distribution(m,env.observe(),actions,1)
    assert p[1]==1 and np.count_nonzero(p)==1
    g={'seed':3,'terminal':True,'candidate_seat':0,'scores':[-7,7,0,0],'hu':[0]*4,'dealin':[1,0,0,0]}
    state,metric=P.update_constraints(m['constraints'],[g],.1)
    assert state['hu_weight']==pytest.approx(1.08)
    assert state['dealin_weight']==pytest.approx(1.07)
    assert metric['target_hu_rate']==.8 and metric['target_dealin_rate']==.3
    assert metric['mean_net_score']==-7
    with pytest.raises(ValueError):P.update_constraints(m['constraints'],[{**g,'terminal':False}])


def test_pass_memory_and_rule_change_both_actor_and_value_public_state():
    P,m,obs,actions=fixture()
    m['params']['actor_out'][:]=np.linspace(.03,.1,m['hidden'])
    m['params']['value_out'][:]=.03
    p0,v0,r0=P.distribution(m,obs,actions,0)
    changed=copy.deepcopy(obs)
    changed['state'].update(passed_win_value=64,passed_win_rule='higher_until_draw')
    p1,v1,r1=P.distribution(m,changed,actions,0)
    assert not np.array_equal(r0['state'],r1['state']), 'public pass memory missing from critic/actor state'
    assert np.max(np.abs(p1-p0))>1e-8, 'common action columns were canceled by action centering'
    assert np.max(np.abs(v1-v0))>1e-8, 'critic must see the same public pass memory'

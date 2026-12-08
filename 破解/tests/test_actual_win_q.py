import copy
import importlib
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pytest
from training.rules import ProfitRulesConfig


def module():
    assert importlib.util.find_spec('training.actual_win_q') is not None, 'actual public-offer Q module is not implemented'
    return importlib.import_module('training.actual_win_q')


def case(zimo=True):
    hand=[0,1,2,3,4,5,6,7,8,9,10,11,13,13]
    if not zimo:hand=hand[:-1]
    tile=lambda code:{'suit':code//9,'rank':code%9+1}
    return {'case_id':'ignored-id','hand_id':'ignored-hand','group_id':'ignored-group','split':'train',
        'source':{'kind':'actual_simulation','game_seed':1,'first_legal_win_offer_index':1},
        'available':['discard','zimo'] if zimo else ['hu','guo'],
        'observation':{'my_index':0,'hand':list(map(tile,hand)),'melds':[],
            'opponent_melds':{'1':[],'2':[],'3':[]},'discards':{'0':[],'1':[] if zimo else [tile(13)],'2':[],'3':[]},
            'river':[] if zimo else [tile(13)],'dingque_suit':2,'dingque_suits':{'0':2,'1':2,'2':2,'3':2},
            'won_players':[],'remaining_tiles':24,'is_my_turn':zimo,'has_drawn':zimo,
            'pending_tile':None if zimo else tile(13),'pending_source':None if zimo else 1,
            'passed_win_value':None,'passed_win_rule':'none',
            'win_offer':{'kind':'zimo' if zimo else 'hu','payment_per_payer':16 if zimo else 2,
                         'payers':3 if zimo else 1,'total_income':48 if zimo else 2}}}


def test_compact_frozen_features_and_parameter_count():
    Q=module();rules=ProfitRulesConfig();m=Q.new_model(rules)
    assert Q.STATE_DIM==len(Q.FEATURES)==28
    assert len(set(Q.FEATURES))==28
    assert sum(v.size for v in m['params'].values())==275
    assert m['schema']=='experimental-actual-public-offer-win-q-v1'
    assert m['actions']==['accept','decline']
    x=Q.features(case(),rules)
    assert x.shape==(28,) and np.isfinite(x).all()


def test_public_injection_and_source_ids_do_not_change_features_or_quote():
    Q=module();rules=ProfitRulesConfig();c=case();before=Q.features(c,rules)
    changed=copy.deepcopy(c);changed.update(case_id='other',hand_id='x',group_id='y',split='test',target=999)
    changed['source']={'game_seed':999,'private_label':999}
    changed['observation'].update(hands=[[9]*13]*4,wall=[8]*90,initial_context_audit={'last_kong':True},
        next_offer={'total_income':999},first_future_hero_discard=9,world_targets=[999],target=999)
    np.testing.assert_array_equal(before,Q.features(changed,rules))
    assert Q.quoted_accept_income(changed,rules)==48


def test_quote_not_plain_recomputed_and_encoder_does_not_run_decline_policy():
    Q=module();rules=ProfitRulesConfig()
    with (patch.object(Q.Sem,'known_accept_income',side_effect=AssertionError('plain re-score forbidden')),
          patch.object(Q.Sem.S,'public_discard',side_effect=AssertionError('deadline policy forbidden'))):
        assert Q.quoted_accept_income(case(),rules)==48
        assert np.isfinite(Q.features(case(),rules)).all()
    smaller=case();smaller['observation']['win_offer'].update(payment_per_payer=8,total_income=24)
    assert Q.features(case(),rules)[0]>Q.features(smaller,rules)[0]


def test_has_drawn_is_explicit_and_singular_pass_memory_is_preserved():
    Q=module();rules=ProfitRulesConfig();c=case(False)
    before=Q.features(c,rules);c['observation']['has_drawn']=True
    after=Q.features(c,rules)
    assert before[Q.FEATURES.index('has_drawn')]==0 and after[Q.FEATURES.index('has_drawn')]==1
    bad=case();bad['observation']['has_drawn']=False
    with pytest.raises(ValueError,match='draw|phase'):Q.features(bad,rules)
    locked=case(False);locked['observation'].update(passed_win_value=1,passed_win_rule='higher_until_draw')
    r=ProfitRulesConfig(passed_win='higher_until_draw')
    x=Q.features(locked,r)
    assert x[Q.FEATURES.index('passed_value_present')]==1
    assert x[Q.FEATURES.index('passed_value')]>0


@pytest.mark.parametrize('mutation',['missing','nan','inconsistent','payers','kind','draw_bool'])
def test_untrusted_or_inconsistent_public_quote_is_rejected(mutation):
    Q=module();c=case()
    if mutation=='missing':c['observation'].pop('win_offer')
    elif mutation=='nan':c['observation']['win_offer']['total_income']=float('nan')
    elif mutation=='inconsistent':c['observation']['win_offer']['total_income']=47
    elif mutation=='payers':c['observation']['win_offer']['payers']=True
    elif mutation=='kind':c['observation']['win_offer']['kind']='hu'
    else:c['observation']['has_drawn']=1
    with pytest.raises(ValueError):Q.features(c,ProfitRulesConfig())


def test_ron_source_history_tail_and_physical_river_are_required_not_global_tail():
    Q=module();c=case(False);c['observation']['river'].append({'suit':2,'rank':9})
    assert np.isfinite(Q.features(c,ProfitRulesConfig())).all(), 'global river is seat-concatenated'
    for key in ('river','discards'):
        bad=copy.deepcopy(c)
        if key=='river':bad['observation']['river']=[{'suit':2,'rank':9}]
        else:bad['observation']['discards']['1']=[]
        with pytest.raises(ValueError,match='ron|river|source'):Q.features(bad,ProfitRulesConfig())
    bad=case(False);bad['observation']['river']*=5
    with pytest.raises(ValueError,match='physical|inventory|copies'):Q.features(bad,ProfitRulesConfig())


def test_zimo_unknown_draw_identity_not_invented_and_native_meld_is_retained():
    Q=module();c=case();x=Q.features(c,ProfitRulesConfig())
    assert x[Q.FEATURES.index('opportunity_tile_known')]==0
    c['observation']['drawn_tile']={'suit':1,'rank':5}
    assert Q.features(c,ProfitRulesConfig())[Q.FEATURES.index('opportunity_tile_known')]==1
    c=case();c['observation']['hand']=[{'suit':t//9,'rank':t%9+1} for t in [1,2,3,4,5,6,9,10,11,13,13]]
    c['observation']['melds']=[{'type':'gang','tiles':[{'suit':0,'rank':1}]*4,
        'kind':'an','gang_kind':'an','from_who':0,'concealed':True}]
    y=Q.features(c,ProfitRulesConfig())
    assert y[Q.FEATURES.index('own_melds')]==.25 and y[Q.FEATURES.index('own_kongs')]==.25
    assert Q.quoted_accept_income(c,ProfitRulesConfig())==48


def test_wait_lack_support_uses_only_active_public_lacks_and_live_wait_copies():
    Q=module();a=case(False);b=copy.deepcopy(a)
    b['observation']['dingque_suits'].update({'1':1,'2':1})
    idx=Q.FEATURES.index('wait_lack_support')
    assert Q.features(a,ProfitRulesConfig())[idx]==0
    assert Q.features(b,ProfitRulesConfig())[idx]==pytest.approx(2/3)
    b['observation']['won_players']=[2]
    assert Q.features(b,ProfitRulesConfig())[idx]==pytest.approx(.5)
    dead=case(False);dead['observation']['river']*=3
    dead['observation']['dingque_suits'].update({'1':1,'2':1})
    assert Q.features(dead,ProfitRulesConfig())[idx]==0


def test_predict_anchors_accept_events_and_net_floor_but_continue_is_unclipped():
    Q=module();m=Q.new_model(ProfitRulesConfig());x=np.zeros((2,28));a=np.array([0,1]);anchors=np.array([1.5,1.5])
    m['params']['c'][:]=[-100,-100,100]
    pred=Q.predict(m,x,a,anchors);raw=Q.raw_predict(m,x,a,anchors)
    assert pred[0,0]>=1.5 and pred[0,1:].tolist()==[1.,0.]
    assert pred[1,0]<0 and raw[0,1]<.01 and raw[0,2]>.99


def test_masked_loss_accept_events_zero_and_all_275_gradients_finite_difference():
    Q=module();rng=np.random.default_rng(813)
    m=Q.new_model(ProfitRulesConfig());m['params']['V'][:]=rng.normal(0,.1,m['params']['V'].shape)
    x=rng.normal(0,.2,(4,28));actions=np.array([0,1,0,1]);anchors=np.array([.5,.5,1.,1.])
    target=np.array([[.6,1,0],[.2,0,1],[1.2,1,0],[1.5,1,0]])
    loss,g=Q.loss_gradients(m,x,actions,anchors,target)
    eps=1e-5
    for name,param in m['params'].items():
        for coord in np.ndindex(param.shape):
            old=param[coord];param[coord]=old+eps;plus=Q.loss_gradients(m,x,actions,anchors,target)[0]
            param[coord]=old-eps;minus=Q.loss_gradients(m,x,actions,anchors,target)[0];param[coord]=old
            assert g[name][coord]==pytest.approx((plus-minus)/(2*eps),abs=2e-7), (name,coord)
    la,ga=Q.loss_gradients(m,x[[0,2]],np.array([0,0]),anchors[[0,2]],target[[0,2]])
    assert np.count_nonzero(ga['V'][:,1:])==0 and np.count_nonzero(ga['c'][1:])==0
    m['params']['c'][1:]=[100,-100]
    assert Q.loss_gradients(m,x[[0,2]],np.array([0,0]),anchors[[0,2]],target[[0,2]])[0]==pytest.approx(la)


def test_fixed_utility_and_accept_tie_break():
    Q=module()
    assert Q.select(np.array([[.2,1,0],[1.2,0,0]]))==0
    assert Q.select(np.array([[.2,1,0],[.3,1,0]]))==1
    assert Q.select(np.array([[.2,1,0],[1.,.1,.5]]))==0


def test_new_schema_roundtrip_and_strong_source_rules_binding(tmp_path):
    Q=module();m=Q.new_model(ProfitRulesConfig());path=tmp_path/'actual.json';Q.save_model(m,path)
    loaded=Q.load_model(path)
    assert Q.fingerprint(m)==Q.fingerprint(loaded)
    with patch.object(Q,'source_fingerprint',return_value='f'*64):
        with pytest.raises(ValueError,match='source'):Q.load_model(path)
    for field,value in [('schema',Q.Sem.VERSION),('source_sha256','0'*64),('state_dim',29),
                        ('selection_rule','net-only'),('actual_worlds_per_root',16)]:
        raw=json.loads(path.read_text(encoding='utf8'));raw[field]=value
        raw['fingerprint']=Q.fingerprint(raw);changed=tmp_path/(field+'.json');changed.write_text(json.dumps(raw),encoding='utf8')
        with pytest.raises(ValueError):Q.load_model(changed)


def test_fixed_training_configuration_rejects_tuning_before_fit():
    Q=module()
    with pytest.raises(ValueError,match='fixed|precommitted'):
        Q.train({},epochs=1)

"""Public-relative learning must not learn root offsets or hidden fields."""
import copy
import importlib
import importlib.util
import numpy as np
import pytest
from training.rules import ProfitRulesConfig, PENG_CLEARING_PROFILE


def module():
    assert importlib.util.find_spec('training.public_discard_advantage') is not None
    return importlib.import_module('training.public_discard_advantage')


def case():
    return {'available':['discard'],'observation':{
        'my_index':0,'hand':cards([0,0,1,2,3,4,5,6,7,9,10,11,12,13]),
        'melds':[],'opponent_melds':[[],[],[],[]],
        'dingque_suit':2,'dingque_suits':[2,0,1,2],
        'discards':[[],[],[],[]],'river':[],'won_players':[],
        'remaining_tiles':40,'is_my_turn':True,'has_drawn':True}}


def rules():return ProfitRulesConfig(profile=PENG_CLEARING_PROFILE)
def cards(codes):return [{'suit':t//9,'rank':t%9+1} for t in codes]


def test_baseline_exact_zero_and_public_fields_only():
    M=module();c=case();base={'type':'discard','tile':13}
    tiles,x=M.features(c,[13,7],base,rules())
    assert tiles==[13,7] and x.shape==(2,len(M.FEATURES))
    assert np.array_equal(x[0],np.zeros(len(M.FEATURES)))
    changed=copy.deepcopy(c)
    changed.update(future_result=999,opponent_hands=[[2]*13]*4,world_seed=999)
    changed['observation'].update(scores=[999]*4,wall=[2]*40,opponent_hands=[[2]*13]*4,future_events=['hu'])
    assert np.array_equal(M.features(changed,[13,7],base,rules())[1],x)


def test_suit_permutation_preserves_compact_features():
    M=module();c=case();base={'type':'discard','tile':13}
    x=M.features(c,[13,7],base,rules())[1]
    def swap(t):return t+9 if t<9 else t-9 if t<18 else t
    other=copy.deepcopy(c);s=other['observation']
    s['hand']=cards([swap(t['suit']*9+t['rank']-1) for t in s['hand']])
    s['dingque_suits']=[1 if t==0 else 0 if t==1 else t for t in s['dingque_suits']]
    assert np.allclose(M.features(other,[swap(13),swap(7)],{'type':'discard','tile':swap(13)},rules())[1],x)


def test_complete_win_and_illegal_candidate_rejected():
    M=module();c=case()
    with pytest.raises(ValueError):M.features(c,[26],{'type':'discard','tile':13},rules())
    c['observation']['hand']=cards([0,0,1,2,3,4,5,6,9,10,11,12,13,14])
    for draw in (None,False,True):
        c['observation']['has_drawn']=draw
        with pytest.raises(ValueError,match='complete'):M.features(c,[14],{'type':'discard','tile':14},rules())


def test_paired_ridge_has_no_intercept_and_does_not_weight_worlds_as_roots():
    M=module();x=np.zeros((3,len(M.FEATURES)));x[:,0]=[0,1,2]
    roots=[{'split':'train','case':{'case_id':'a'},'hand_id':'h1','group_id':'F01',
            'relative_features':x,'target':np.array([[4,.5,.1],[5,.6,.2],[6,.7,.3]]),
            'baseline_index':0,'actions':[0,1,2],'worlds':16}]
    a,y,w=M.training_arrays(roots)
    assert a.shape==(2,len(M.FEATURES)) and np.allclose(y,[[1,.1,.1],[2,.2,.2]])
    assert np.allclose(w,[.5,.5])
    m=M.fit_arrays(a,y,w,alpha=1.)
    assert np.array_equal(M.predict(m,np.zeros((1,len(M.FEATURES)))),np.zeros((1,3)))
    assert np.allclose(M.predict(m,a),a@m['weights'])
    assert M.predict(m,a)[1,0]>M.predict(m,a)[0,0]>0


def test_cross_split_hand_or_session_rejected():
    M=module();r={'split':'train','case':{'case_id':'a'},'hand_id':'h1','group_id':'F01'}
    other={**r,'split':'validation','case':{'case_id':'b'}}
    with pytest.raises(ValueError):M.training_arrays([r,other])


def test_bad_arrays_or_regularization_rejected():
    M=module();x=np.zeros((1,len(M.FEATURES)));y=np.zeros((1,3))
    for alpha in (0,-1,float('nan')):
        with pytest.raises(ValueError):M.fit_arrays(x,y,np.ones(1),alpha=alpha)
    with pytest.raises(ValueError):M.fit_arrays(x,np.full((1,3),float('nan')),np.ones(1))


def test_serialized_model_binds_feature_source_and_scoring(tmp_path,monkeypatch):
    M=module();x=np.zeros((2,len(M.FEATURES)));x[1,0]=1
    m=M.fit_arrays(x,np.array([[0,0,0],[1,.1,-.1]]),np.ones(2))
    m.update(rules=rules().to_dict(),rules_fingerprint=rules().fingerprint(),
             training={'source_sha256':M.source_fingerprint()})
    path=tmp_path/'candidate.json';M.save_model(m,path)
    restored=M.load_model(path)
    assert np.array_equal(M.predict(restored,x),M.predict(m,x))
    monkeypatch.setattr(M,'source_fingerprint',lambda:'changed-canonical-input')
    with pytest.raises(ValueError,match='source'):M.load_model(path)

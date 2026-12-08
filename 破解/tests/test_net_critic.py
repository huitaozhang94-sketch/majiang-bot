import copy
import pytest
from training import net_critic as N
from training.environment import tile


def case():
    return {'available':['discard'],'observation':{'hand':[tile(t) for t in [0,0,1,2,4,5,7,9,10,12,13,15,16,17]],
        'melds':[],'opponent_melds':{},'river':[],'discards':{},'my_index':0,'dingque_suit':2,
        'dingque_suits':[2]*4,'remaining_tiles':55,'won_players':[],'is_my_turn':True}}


def test_public_action_features_ignore_hidden_or_later_actual_outcomes():
    c=case();a={'type':'discard','tile':0};before=copy.deepcopy(c)
    x=N.features(c,a)
    assert c==before and len(x)==len(N.FEATURES)
    c['observation'].update(hidden_hands=[[2]*13]*4,wall=[3]*55,outcome=9999)
    assert N.features(c,a)==x
    assert all(0<=v<=1 for v in x)


def test_illegal_candidate_cannot_get_a_valid_feature_row():
    with pytest.raises(ValueError):N.features(case(),{'type':'discard','tile':26})
    with pytest.raises(ValueError):N.features(case(),{'type':'gang','tile':0,'kind':'an'})


def test_fit_uses_terminal_net_only_with_whole_hand_weights_and_stays_disabled():
    c=case();xs=[N.features(c,{'type':'discard','tile':t}) for t in (0,1,2,4)]
    rows=[{'hand_id':f'h{i//2}','x':x,'target_net':float(i-2),'terminal_complete':True,'ledger_conserved':True} for i,x in enumerate(xs)]
    m=N.fit(rows,l2=10)
    assert m['production_enabled'] is False
    assert len(N.predict(m,xs))==4
    altered=copy.deepcopy(rows);altered[0]['terminal_complete']=False
    with pytest.raises(ValueError):N.fit(altered)

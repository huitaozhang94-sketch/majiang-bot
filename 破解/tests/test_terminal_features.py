"""Public features distinguish a present offer from future unseen inventory."""
import copy
import math
import pytest
from training.environment import tile
from training.net_environment import NATIVE_OPTIONS


def observation(ron=False,last_copy=False):
    hand=[1,1,2,3,4,6,7,12,13,14,15,16,16,16]
    if ron:hand.remove(15)
    river=[tile(5)]*(4 if last_copy else 1) if ron else []
    state={'hand':list(map(tile,hand)),'melds':[],'meld_kinds':[],
        'opponent_melds':[[],[[tile(8)]*4],[],[]],'opponent_meld_kinds':[[],['an'],[],[]],
        'discards':[[],river,[],[]],'river':river,'my_index':0,'is_my_turn':not ron,
        'remaining_tiles':36,'dingque':2,'dingque_suits':[2]*4,'won_players':[],
        'has_drawn':not ron,'room_options':dict(NATIVE_OPTIONS),'round_number':1,
        'current_tile':tile(5) if ron else None,'pending_source':1 if ron else None,
        'pending_kind':'discard' if ron else None,'passed_win_rule':'none','passed_win_value':None}
    return {'state':state,'available':['hu','guo'] if ron else ['discard'],'room':'178644'}


def test_feature_vector_is_public_immutable_and_does_not_use_simulator_win_offer():
    from training import terminal_features as F
    obs=observation();before=copy.deepcopy(obs)
    a=F.features(obs,{'type':'discard','tile':12})
    assert len(a)==len(F.FEATURE_NAMES) and all(math.isfinite(v) and -1<=v<=1 for v in a)
    obs['state']['win_offer']={'future_income':100000,'payment_per_payer':32}
    assert F.features(obs,{'type':'discard','tile':12})==a
    del obs['state']['win_offer'];assert obs==before
    obs['state']['wall']=[5]*4
    with pytest.raises(ValueError,match='non-public'):F.features(obs,{'type':'discard','tile':12})


def test_last_visible_offered_tile_can_hu_but_has_no_future_live_copies():
    from training import terminal_features as F
    obs=observation(ron=True,last_copy=True)
    hu=F.features(obs,{'type':'hu'});guo=F.features(obs,{'type':'guo'})
    values=dict(zip(F.FEATURE_NAMES,hu))
    assert values['ready_live_copies_div108']==0
    assert values['context_offer_known_pattern_div32']>0
    assert hu!=guo


def test_local_future_capacity_excludes_exhausted_same_tiles_and_sequences():
    from training import terminal_features as F
    counts={4:4,5:3,6:4,3:4,7:4}
    assert F.future_local_capacity(5,counts,4,False)==0
    assert F.future_local_capacity(5,{5:2},4,False)==1
    assert F.future_local_capacity(5,{5:3},0,False)==1
    assert F.future_local_capacity(5,{5:0},0,True)==0


def test_robbed_fourth_tile_is_available_now_but_never_a_future_unseen_copy():
    from training import terminal_features as F
    obs=observation(ron=True);s=obs['state'];s['river']=[];s['discards']=[[],[],[],[]]
    s['opponent_melds'][1].append([tile(5)]*3);s['opponent_meld_kinds'][1].append('peng')
    s['pending_kind']='rob'
    for action in ('hu','guo'):
        x=dict(zip(F.FEATURE_NAMES,F.features(obs,{'type':action})))
        assert x['ready_live_copies_div108']==0
        assert x['context_offer_known_pattern_div32']>0


def test_native_pending_only_and_simulator_current_tile_features_are_equal():
    from training import terminal_features as F
    from training.public_win_search import _canonical_state
    raw=observation(ron=True)
    native=dict(raw,state=_canonical_state(raw))
    native['state'].pop('current_tile')
    native['available']=['hu','pass']
    assert F.features(native,{'type':'hu'})==F.features(raw,{'type':'hu'})
    assert F.features(native,{'type':'guo'})==F.features(raw,{'type':'guo'})

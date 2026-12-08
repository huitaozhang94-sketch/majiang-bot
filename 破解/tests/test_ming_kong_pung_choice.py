import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import decider as C

def body():
    b=copy.deepcopy(json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-pung-vs-kong/case.json').read_text(encoding='utf8'))['body'])
    # Constructed public context: 6筒 is exactly safe against all active seats.
    b['state']['dingque_suits']={'0':2,'1':1,'2':1,'3':1}
    # Two 6筒 are publicly spent: kong leaves one live copy, pung waits on
    # four 8万 and still retains the 7万 root in the concealed structure.
    b['state']['river']=[C.V.tile(14),C.V.tile(14),C.V.tile(6)]
    b['state']['discards']['2']=[C.V.tile(14),C.V.tile(14)]
    return b

def test_pung_keeps_fourth_copy_as_live_structure_and_same_root_value():
    b=body();old=copy.deepcopy(b);r=C.decide_state(b)
    assert r['action_type']=='peng' and b==old
    m=r['analysis']['ming_call_comparison']
    assert m['chosen']=='peng' and m['pung']['planned_discard']=='Tile(tong,6)'
    assert m['kong']['live_outs']==1 and m['pung']['live_outs']==4
    assert m['kong']['fan_values']==m['pung']['fan_values']==[2.]
    assert m['kong']['draws']['3']==4

def test_missing_pung_button_never_generates_pung():
    b=body();b['available']=['gang','pass'];r=C.decide_state(b)
    assert r['action_type']!='peng'

def test_legal_win_still_precedes_pung_and_kong():
    b=body();h=C.E.parse_hand('111万234万567筒8899筒')
    b['state']['hand']=[C.V.tile(c) for c in h]
    b['state']['river']=[C.V.tile(16)];b['state']['discards']={'1':[C.V.tile(16)]}
    b['available']=['hu','peng','gang','pass']
    r=C.decide_state(b)
    assert r['action_type']=='hu'

def test_next_real_discard_can_preserve_the_fourth_tile():
    b=body();s=b['state'];h=C.hand_from_state(s)
    after,next_state=C.V.pung_state(h,6,s)
    next_state.update(is_my_turn=True,has_drawn=False,pending_actions=[],pending_tile=None)
    r=C.decide_state({'state':next_state,'available':['discard']})
    assert r['action_type']=='discard' and r['tile_label']=='Tile(tong,6)'
    assert r['analysis']['waits']=={'Tile(wan,8)':4}

def test_high_threat_does_not_select_pung_for_width_alone():
    b=body()
    with patch('defense.threat_level',return_value=.9):r=C.decide_state(b)
    assert r['action_type']=='gang'

def test_appended_fourth_copy_is_normalized_before_comparison():
    b=body();b['state']['hand'].append(C.V.tile(6));b['state']['pending_tile']=C.V.tile(6)
    r=C.decide_state(b)
    assert r['action_type']=='peng' and r['analysis']['ming_call_comparison']['pung']['live_outs']==4

def test_comparison_does_not_assume_a_discard_the_next_policy_would_reject():
    b=body();s=b['state'];hand=C.hand_from_state(s)
    # If the follow-up actor chooses to throw the fourth 7万, the wider
    # 8万 wait and retained root cannot be used as the reason to pung.
    with patch.object(C,'decide_state',return_value={'action_type':'discard','tile_label':'Tile(wan,7)'}):
        r=C._compare_ming_responses(hand,0,b['available'],s,6,'validated','river+opponent_discard',request=b)
    assert r['action_type']=='gang'

def test_kong_bonus_can_keep_kong_when_it_compensates_the_narrower_wait():
    b=body();b['state']['river']=[C.V.tile(6)];b['state']['discards'].pop('2')
    r=C.decide_state(b)
    assert r['action_type']=='gang'
    assert r['analysis']['ming_call_comparison']['kong']['supplement_win_bonus_bound']>0

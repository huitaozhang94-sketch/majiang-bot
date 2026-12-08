"""Known selfdraw caps affect attack only, preserving structural fan APIs."""
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
import decision_value as V
import strategy_value as S

KNOWN={'room_options':{'byFengDing':5,'byZiMoJiaBei':2}}


def test_equal_capped_payouts_have_equal_selfdraw_attack_without_rewriting_raw_value():
    a=V.wait_summary({8:{'count':3,'fan':16,'name':'清对+金钩钓'}},KNOWN)
    b=V.wait_summary({8:{'count':3,'fan':64,'name':'清对+金钩钓+根×2'}},KNOWN)
    assert a['wait_value']==48 and b['wait_value']==192
    assert b['waits'][8]['fan']==64
    assert a['self_draw_base_wait_value']==b['self_draw_base_wait_value']==48
    assert S.ready_value(a,91,4)==S.ready_value(b,91,4)


def test_known_cap_preserves_below_cap_units_and_prefers_more_capped_live_copies():
    small=V.wait_summary({0:{'count':2,'fan':4,'name':'test'}},KNOWN)
    assert small['self_draw_base_wait_value']==small['wait_value']==8
    wide=V.wait_summary({0:{'count':4,'fan':16,'name':'test'}},KNOWN)
    narrow=V.wait_summary({1:{'count':2,'fan':64,'name':'test'}},KNOWN)
    assert S.ready_value(wide,90,4)>S.ready_value(narrow,90,4)


@pytest.mark.parametrize('opts',[{}, {'byFengDing':5},{'byFengDing':4,'byZiMoJiaBei':2},
                                 {'byFengDing':5,'byZiMoJiaBei':1}])
def test_unknown_cap_or_selfdraw_mode_keeps_legacy_attack(opts):
    value=V.wait_summary({8:{'count':3,'fan':64,'name':'test'}},{'room_options':opts})
    assert 'self_draw_base_wait_value' not in value
    assert S.ready_value(value,91,1)==pytest.approx(192/91)


def test_summary_applies_cap_but_current_win_keeps_uncapped_pattern_value():
    hand=[8]
    tiles=lambda c,n:[{'suit':c//9,'rank':c%9+1} for _ in range(n)]
    state={'my_index':0,'hand':tiles(8,1),'melds':[
        {'type':'peng' if c in (0,1) else 'gang','tiles':tiles(c,3 if c in (0,1) else 4),
         'from_who':1} for c in (0,1,3,6)],'river':[],
        'opponent_melds':{'1':[],'2':[],'3':[]},'discards':{'0':[],'1':[],'2':[],'3':[]},
        'dingque_suit':2,'room_options':{'byFengDing':5,'byZiMoJiaBei':2}}
    value=V.summary(hand,4,state)
    assert value['wait_value']==192 and value['self_draw_base_wait_value']==48
    assert V.winning_value([8,8],4,state)['fan']==64

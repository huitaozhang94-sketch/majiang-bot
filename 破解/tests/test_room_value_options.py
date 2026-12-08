"""Known scoring switches survive the public valuation layer."""
import copy
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'srv'),str(Path(__file__).resolve().parents[1]/'engine')]
import decision_value as V

DUI=[0,0,0,1,1,1,9,9,9,10,10,10,4,4]
WIN=[0,1,2,3,4,5,9,10,11,12,13,14,15,15]


def cards(codes):return [{'suit':c//9,'rank':c%9+1} for c in codes]
def state(hand,river=()):
    return {'my_index':0,'hand':cards(hand),'river':cards(river),'melds':[],
        'opponent_melds':{'1':[],'2':[],'3':[]},'discards':{'0':[],'1':[],'2':[],'3':[]},
        'dingque_suit':2,'dingque_suits':{'0':2,'1':1,'2':0,'3':2},
        'room_options':{'byMenQingZhongZhang':0,'byDuiDuiHu2Fan':1,'byKaErTiao':0,
                        'byHuJueZhangJiaFan':1,'byFengDing':5,'byZiMoJiaBei':2}}


def test_room_switches_pass_to_engine_and_are_part_of_fan_cache_key():
    s=state(DUI);before=copy.deepcopy(s)
    assert V.winning_value(DUI,0,s)['fan']==4
    s['room_options']['byDuiDuiHu2Fan']=0
    assert V.winning_value(DUI,0,s)['fan']==2
    s['room_options']['byDuiDuiHu2Fan']=1
    assert V.winning_value(DUI,0,s)['fan']==4
    assert before['hand']==s['hand']


def test_future_absolute_wait_uses_public_copies_not_own_hidden_triplet():
    hand=WIN.copy();hand.remove(3);s=state(hand,[3,3,3])
    waits=V.live_waits(hand,0,s)
    assert waits[3]['count']==1 and waits[3]['fan']==2
    assert '绝张' in waits[3]['name'] and waits[6]['fan']==1
    s['room_options']['byHuJueZhangJiaFan']=0
    assert V.live_waits(hand,0,s)[3]['fan']==1


def test_current_selfdraw_and_ron_require_explicit_tile_and_consistent_inventory():
    own=state(WIN,[3,3,3]);own.update(is_my_turn=True,drawn_tile=cards([3])[0])
    assert V.winning_value(WIN,0,own,winning_tile=3,win_kind='self_draw')['fan']==2
    assert V.winning_value(WIN,0,own)['fan']==1  # no guessed draw identity
    ronhand=WIN.copy();ronhand.remove(3);ron=state(ronhand,[3,3,3,3])
    assert V.winning_value(WIN,0,ron,winning_tile=3,win_kind='discard_win')['fan']==2
    own['river']=cards([3]*4)  # would require a fifth physical copy
    assert V.winning_value(WIN,0,own,winning_tile=3,win_kind='self_draw')['fan']==1


def test_stale_selfdraw_identity_cannot_award_absolute_bonus():
    s=state(WIN,[16]*3)
    s.update(is_my_turn=True,has_drawn=True,drawn_tile=cards([16])[0])
    assert V.winning_value(WIN,0,s,winning_tile=16,win_kind='self_draw')['fan']==1
    import decider as C
    assert C._describe_win_value({'state':s,'available':['zimo','discard']},
                                {'action_type':'zimo'})['base_fan']==1


def test_rob_kong_does_not_extrapolate_normal_absolute_bonus():
    hand=WIN.copy();hand.remove(3);s=state(hand,[3])
    s['opponent_melds']['1']=[{'type':'peng','tiles':cards([3]*3)}]
    s.update(is_my_turn=False,pending_tile=cards([3])[0],last_discard_player=1,
             pending_kind='rob',qiang_gang=True,won_players=[])
    assert V.winning_value(WIN,0,s,winning_tile=3,win_kind='discard_win')['fan']==1
    import decider as C
    value=C._describe_win_value({'state':s,'available':['hu','guo']},{'action_type':'hu'})
    assert value['base_fan']==1
    assert value['win_kind']=='rob_kong'


def test_declared_five_fan_limit_is_separate_from_uncapped_structural_value():
    s=state(DUI)
    assert V.room_limit(s)=={'fan_cap':5,'multiplier_cap':32,'zimo_mode':'add_fan',
        'basis':'observed room setting; other compound and special bonuses remain incomplete'}
    assert V.winning_value(DUI,0,s)['fan']==4
    del s['room_options']['byFengDing']
    assert V.room_limit(s) is None


def test_current_win_description_carries_confirmed_limit_and_public_absolute_bonus():
    import decider as C
    hand=WIN.copy();hand.remove(3);s=state(hand,[3]*4)
    s.update(is_my_turn=False,pending_tile=cards([3])[0],last_discard_player=1,won_players=[])
    s['discards']['1']=cards([3]*4)
    value=C._describe_win_value({'state':s,'available':['hu','guo']},{'action_type':'hu'})
    assert value['base_fan']==2
    assert value['room_limit']['multiplier_cap']==32
    assert value['known_pattern_per_payer_estimate']==2
    assert value['pass_expected_value'] is None
    import advice_text as A
    text=A.describe({'state':s,'available':['hu','guo']},{'action_type':'hu','analysis':{'hu_value':value}})
    assert '5番' in text and '32倍' in text and '杠分' in text

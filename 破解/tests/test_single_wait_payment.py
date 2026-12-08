from copy import deepcopy
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
import decider as C
from live_advice import evening_room_scoring as room, single_wait_payment as payment
from training.evening_room_environment import EveningRoomEnvironment


def pung(c):
    return dict(type='peng',tiles=[C.V.tile(c)]*3,from_who=3)


def board(groups=None):
    groups=groups or [pung(c) for c in (1,2,4,6)]
    hand=[0,0,3,5,7,8,9,9,10,11,12,13,14,15]
    river=[C.V.tile(c) for c in (16,17,20,22,24,25,26,11,13,15)]
    state=dict(hand=[C.V.tile(c) for c in hand],melds=[],my_index=3,is_my_turn=True,game_over=False,
               dingque_suit=2,dingque_suits={'0':2,'1':1,'2':0,'3':2},present_seats=[0,1,2,3],
               won_players=[],opponent_melds={'0':groups},remaining_tiles=45,river=river.copy(),
               discards={'0':river[:4],'1':river[4:7],'2':river[7:],'3':[g['tiles'][0] for g in groups]},
               room_options=EveningRoomEnvironment(0)._known_room_options(),pending_actions=[])
    return dict(ruleset='sichuan',state=state,room='same-room-options',available=['discard'])


@pytest.fixture(autouse=True)
def installed(monkeypatch):
    monkeypatch.setattr(C,'RR',room.make_adapter(C.RR))


def response():
    return dict(action_type='discard',tile_label=C.label_of(3),analysis={'explanation':'原来的建议'})


def test_proves_capped_cleared_single_wait_and_keeps_action():
    b,x=board(),response()
    saved=deepcopy((b,x))
    result=payment.annotate(b,x,C)
    assert result['action_type']==x['action_type'] and result['tile_label']==x['tile_label']
    report=result['analysis']['single_wait_payment']
    assert report['tile']==x['tile_label'] and report['unit']=='base_multiplier'
    assert [(r['seat'],r['multiplier']) for r in report['opponents']]==[(0,32)]
    assert '清对' in report['opponents'][0]['pattern'] and '金钩钓' in report['opponents'][0]['pattern']
    assert '单吊4万' in result['analysis']['explanation'] and '32倍底分' in result['analysis']['explanation']
    assert payment.annotate(b,result,C) is result
    assert (b,x)==saved


@pytest.mark.parametrize('change',[
    {'won_players':[0]}, {'game_over':True}, {'is_my_turn':False}, {'pending_actions':['gang']},
    {'dingque_suits':{'0':0,'1':1,'2':0,'3':2}}, {'dingque_suits':{}},
    {'present_seats':[0,2,3]}, {'pending_tile':{'suit':0,'rank':4}}, {'river':[{'suit':0,'rank':4}]*3},
    {'room_options':{}}, {'passed_win_values':[32,None,None,None]}, {'passed_win_values':'unknown'},
    {'rule_context':{'current_draw':{'replacement':True}}}, {'rob_kong':True},
    {'hand_sizes':{'0':4}}, {'stage':'hu_response'}, {'win_offer':{'tile':3}},
])
def test_missing_contradictory_or_restricted_state_does_not_show_amount(change):
    b,x=board(),response()
    b['state'].update(change)
    assert payment.annotate(b,x,C) is x


def test_discard_owned_and_legal_and_no_unknown_room_flags():
    for f in ('missing_tile','must_clear','changed_rules','menu','different_action','late','own_kong','ambiguous_pattern'):
        b,x=board(),response();s=b['state']
        if f=='missing_tile':x['tile_label']=C.label_of(18)
        if f=='must_clear':s['hand'][-1]=C.V.tile(19)
        if f=='changed_rules':s['room_options']['byJinGouDiao']=0
        if f=='menu':b['available']=['discard','hu']
        if f=='different_action':x['action_type']='peng'
        if f=='late':
            from live_advice.public_wall import snapshot_wall
            wall=snapshot_wall(s)['tiles']
            from srv.tile_state import visible_counts
            seen=visible_counts(s)
            extra=[C.V.tile(c) for c in range(27) for _ in range(4-seen.get(c,0)) if c!=3][:wall]
            s['river']+=extra;s['discards']['3']+=extra;s['remaining_tiles']=0
        if f=='own_kong':
            s['melds']=[dict(type='gang',tiles=[C.V.tile(16)]*4,from_who=3)]
            del s['hand'][-3:]
        if f=='ambiguous_pattern':
            x['tile_label']=C.label_of(13)
            gs=[pung(c) for c in (1,4,7,10)]
            s['opponent_melds']={'0':gs};s['discards']['3']=[g['tiles'][0] for g in gs]
        assert payment.annotate(b,x,C) is x


def test_multiple_distinct_opponents_evaluated_separately_and_known_pass_gate():
    b,x=board(),response();s=b['state']
    gs=[pung(c) for c in (18,19,21,23)]
    s['opponent_melds']['1']=gs
    s['discards']['3'] += [g['tiles'][0] for g in gs]
    report=payment.annotate(b,x,C)['analysis']['single_wait_payment']
    amounts={r['seat']:r['multiplier'] for r in report['opponents']}
    assert amounts=={0:32,1:8}
    s['passed_win_values']=[None,8,None,None]
    assert [r['seat'] for r in payment.annotate(b,x,C)['analysis']['single_wait_payment']['opponents']]==[0]
    s['passed_win_values'][1]=4
    assert len(payment.annotate(b,x,C)['analysis']['single_wait_payment']['opponents'])==2


def test_public_copy_count_keeps_eyes_feasible_without_an_absolute_copy_bonus():
    b,x=board(),response()
    s=b['state']
    for _ in range(2):
        s['river'].append(C.V.tile(3));s['discards']['0'].append(C.V.tile(3))
    row=payment.annotate(b,x,C)['analysis']['single_wait_payment']['opponents'][0]
    assert '绝张' not in row['pattern']
    s['river'].append(C.V.tile(3));s['discards']['0'].append(C.V.tile(3))
    assert payment.annotate(b,x,C) is x

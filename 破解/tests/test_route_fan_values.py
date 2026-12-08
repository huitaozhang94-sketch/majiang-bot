from copy import deepcopy
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
import decider as C
from live_advice import evening_room_scoring, route_fan_values as F, route_material
from training.evening_room_environment import EveningRoomEnvironment


def body():
    hand=[0,0,0,2,2,2,3,5,5,8,8,8,9,18]
    return dict(ruleset='sichuan',room='511135',available=['discard'],state=dict(
        hand=[C.V.tile(c) for c in hand],my_index=0,melds=[],river=[],opponent_melds={},
        discards={str(i):[] for i in range(4)},present_seats=list(range(4)),remaining_tiles=45,
        is_my_turn=True,game_over=False,won_players=[],dingque_suit=2,dingque_suits={'0':2,'1':1,'2':2,'3':1},
        room_options=EveningRoomEnvironment()._known_room_options()))


def basis(b):
    import route
    hand=C.hand_from_state(b['state']);hand.remove(18)
    value={'shanten':C.E.xiangting(hand,0)}
    p=route.plan_after_discard(b['state'],hand,value)
    assert (value['shanten'],p['route_cn'],p['target_fan'])==(1,'清对',8)
    r=dict(action_type='discard',tile_label=C.label_of(18),analysis=dict(**value,
        route=p['route'],route_cn=p['route_cn'],target_fan=p['target_fan'],plan=p,
        big_hand='清对 8倍',note=route.summarize_plan(p)))
    return route_material.annotate(b,r,C)


@pytest.fixture(autouse=True)
def room(monkeypatch):
    rules=evening_room_scoring.make_adapter(C.RR)
    monkeypatch.setattr(C,'RR',rules)
    monkeypatch.setattr(C.V,'RR',rules)


def test_unready_structural_candidate_matches_training_and_live_hu_price():
    b=body();r=basis(b);old=deepcopy((b,r));out=F.annotate(b,r,C)
    data=out['analysis'];p=data['route_fan_values']
    assert p['selected'] and p['closest']['missing']==2
    assert p['base_multiplier']==data['target_fan']==data['plan']['target_fan']==16
    assert '8倍' not in str((data['big_hand'],data['note'],data['plan']['milestones'],data['plan']['reason']))
    assert (out['action_type'],out['tile_label'])==('discard',C.label_of(18))
    assert (b,r)==old and F.annotate(b,out,C) is out
    # Draw the third six, discard the unrelated one-dot, ron on four characters.
    hand=C.hand_from_state(b['state'])
    hand.remove(18);hand.remove(9);hand.extend((5,3))
    assert len(hand)==14 and C.E.is_hu(hand)
    env=EveningRoomEnvironment();env.hands[0]=hand
    score=env.score_hand(0,context={'winning_tile':3})
    assert '清对' in score['types'] and score['fan']==32  # closed multiplier
    assert p['ordinary_ron_min']<=score['fan'] and p['self_draw_per_payer']==32
    rs=C.RR.bind(b)['state']
    assert C.V._winning_value(hand,0,rs,winning_tile=3)['fan']==score['fan']


def test_prices_only_a_feasible_unready_route_and_preserves_existing_score():
    b=body();r=basis(b)
    for change in (dict(available=['discard','gang']),dict(ruleset='guobiao')):
        assert F.annotate(dict(b,**change),r,C) is r
    for change in (dict(shanten=0),dict(route_material={'candidates':[]})):
        x=dict(r,analysis=dict(r['analysis'],**change))
        assert F.annotate(b,x,C) is x
    x=dict(r,analysis=dict(r['analysis'],route_cn='防守',target_fan=0))
    got=F.annotate(b,x,C)['analysis']
    assert got['target_fan']==0 and not got['route_fan_values']['selected']


def test_authoritative_room_binding_including_old_room_boundary():
    b=body();r=basis(b)
    b['state']['room_options']['byChaHuaZhuXianZhi']=0
    assert F.annotate(b,r,C) is r
    b['room']='178644'
    assert F.annotate(b,r,C)['analysis']['target_fan']==16
    b['state']['room_options'].pop('byYiTiaoLong')
    assert F.annotate(b,r,C) is r

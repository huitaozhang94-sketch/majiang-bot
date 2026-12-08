from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]

from live_advice.lack_stock_bounds import inspect
from live_advice.lack_stock_advice import review
from training.evening_room_environment import EveningRoomEnvironment
from training.environment import tile


def position():
    river=[tile(c) for c in (0,1,9,3)]
    cards=[9,10,11,12,13,14,16,17,17,19,20,23,24,25]
    return dict(ruleset='sichuan',available=['discard'],state=dict(
        my_index=0,is_my_turn=True,game_over=False,present_seats=[0,1,2,3],won_players=[],
        hand=[tile(c) for c in cards],melds=[],opponent_melds={},river=river,
        discards={str(i):[t] for i,t in enumerate(river)},dingque_suit=0,
        dingque_suits={'0':0,'1':2,'2':2,'3':2},
        room_options=EveningRoomEnvironment()._known_room_options()))


def test_three_cleared_peers_force_the_remaining_copy_locations():
    body=position()
    facts=inspect(body)
    assert facts['wall_range']==(51,51)
    assert facts['tiles'][21]==dict(min_wall=4,max_wall=4,unseen=4,excluded={
        1:'cleared_without_kong',2:'cleared_without_kong',3:'cleared_without_kong'})


def test_winner_lack_is_excluded_but_active_replacement_draw_is_unknown():
    body=position()
    state=body['state']
    state['opponent_melds']['2']=[dict(type='gang',gang_kind='an',tiles=[tile(4)]*4)]
    row=inspect(body)['tiles'][21]
    assert row['min_wall']==0 and 2 not in row['excluded']
    state['won_players']=[2]
    result=inspect(body)
    assert result['wall_range'][1]-result['wall_range'][0]==1
    assert result['tiles'][21]['min_wall']==4
    assert result['tiles'][21]['excluded'][2]=='won'


def test_inconsistent_opening_or_unconfirmed_room_abstains():
    body=position()
    body['state']['dingque_suits']['1']=None
    assert inspect(body) is None
    body=position()
    body['state']['room_options'].pop('byDingQue')
    assert inspect(body) is None
    body=position()
    body['state']['current_player']=2
    assert inspect(body) is None


def test_review_preserves_action_and_checks_exchange_proof():
    body=position()
    decider=SimpleNamespace(MS=SimpleNamespace(_label_code=lambda _lbl:21),
                            A=SimpleNamespace(human=lambda _lbl:'4条'))
    original=dict(action_type='discard',tile_label='Tile(tong,8)',analysis=dict(wait_inventory=dict(
        total_unseen=4,waits=[dict(tile='Tile(tiao,4)',unseen=4)],display_text='听口共4张公开未见。',
        stock_estimate={'untouched':True},availability=dict(tiles={21:{'text':'4条旧估计。'}}))))
    previous=deepcopy(original)
    out=review(body,original,decider)
    assert original==previous
    assert (out['action_type'],out['tile_label'])==(original['action_type'],original['tile_label'])
    analysis=out['analysis']['wait_inventory']
    assert '其中牌墙确定有4张。' in analysis['display_text']
    assert '旧估计' not in analysis['display_text']
    assert analysis['stock_estimate']=={'untouched':True}
    original['analysis']['exchange_wait_bounds']={21:{'wall_max':3}}
    assert review(body,original,decider) is original

import numpy as np

from live_advice import exchange_stock
from training.environment import tile
from training.evening_room_environment import EveningRoomEnvironment


def position():
    return dict(hand=[tile(t) for t in (0,0,1,1,2,2,3,3,8,8,9,9,10,10)],
                my_index=0,is_my_turn=True,game_over=False,present_seats=[0,1,2,3],
                won_players=[],melds=[],opponent_melds={},discards={},river=[],
                change_type=2,swap_out_cards=[tile(4),tile(4),tile(5)],round_number=2,
                room_options=EveningRoomEnvironment(0)._known_room_options())


def request(s, menu):
    return dict(state=s,available=menu,ruleset='sichuan',room='123456',
                manual_plan=dict(mode='auto',scope_id='a3018933a14d400389acfed48fe670f1'))


def discard(s,p,t):
    s['discards'].setdefault(str(p),[]).append(tile(t))
    s['river'].append(tile(t))


def test_recipient_must_spend_its_own_gift_and_retired_copies_remain_frozen():
    s=position()
    swap=exchange_stock._shown_exchange(s)
    discard(s,1,4)
    q=exchange_stock.limits(s,swap)[4]
    assert (q['unseen'],q['outside_wall_min'],q['wall_max'])==(3,2,1)
    s['won_players']=[2]
    q=exchange_stock.limits(s,swap)[4]
    assert q['retired_min']==2 and q['future_access_max']==1
    discard(s,2,4)
    q=exchange_stock.limits(s,swap)[4]
    assert (q['unseen'],q['outside_wall_min'],q['wall_max'],q['retired_min'])==(2,1,1,1)


def test_adjacent_receiver_direction_does_not_assign_a_copy_to_one_specific_seat():
    s=position();s['change_type']=1;s['won_players']=[1]
    discard(s,1,4)
    result=exchange_stock.limits(s,exchange_stock._shown_exchange(s))[4]
    assert result['possible_receivers']==[1,3] and result['still_with_receiver_min']==1
    assert result['retired_min']==0 and result['wall_max']==2


def test_zero_remaining_wall_copies_does_not_erase_a_legal_opponent_discard():
    s=position()
    s['hand'][-2:]=[tile(4),tile(4)]
    q=exchange_stock.limits(s,exchange_stock._shown_exchange(s))[4]
    assert (q['unseen'],q['wall_max'],q['future_access_max'])==(2,0,2)
    # One party discards an exchanged copy; it can now be taken on this very offer.
    discard(s,2,4)
    q=exchange_stock.limits(s,exchange_stock._shown_exchange(s))[4]
    assert (q['unseen'],q['wall_max'],q['still_with_receiver_min'])==(1,0,1)


def test_broken_river_and_impossible_disjoint_count_rejected():
    s=position();swap=exchange_stock._shown_exchange(s)
    s['discards']={'2':[tile(4)]}
    assert exchange_stock.limits(s,swap)=={}
    s=position();s['hand'][-3:]=[tile(4)]*3
    assert exchange_stock.limits(s,swap)=={}


def test_confirmation_rejects_previous_round_stale_field_and_wrong_scope():
    s=position()
    tracker=exchange_stock.ConfirmedExchange()
    assert tracker.observe(request(s,['huanpai'])) is None
    assert tracker.observe(request(s,['discard'])) is None
    assert tracker.observe(request(s,['dingquewan','dingquetong','dingquetiao'])) is None
    body=request(s,['discard'])
    assert tracker.observe(body)==((4,4,5),2)
    assert tracker.observe(dict(body,manual_plan=dict(body['manual_plan'],scope_id='a'*32))) is None
    assert tracker.observe(dict(body,diagnostic=True)) is None
    assert tracker.observe(request(dict(s,round_number=3),['discard'])) is None
    assert tracker.observe(request(dict(s,swap_out_cards=[tile(6)]*3),['discard'])) is None
    assert tracker.observe(body) is None
    assert tracker.observe(request(dict(s,discards=[]),['dingque'])) is None


def test_model_conserves_tile_and_seat_totals_and_applies_specific_receiver_minimum():
    s=position();s['hand'][-2:]=[tile(4),tile(4)]
    bound=exchange_stock.with_columns(exchange_stock.limits(s,exchange_stock._shown_exchange(s)),[1,2,3])
    stock=np.full(27,4.,dtype=float)
    for t in s['hand']:
        stock[9*t['suit']+t['rank']-1]-=1
    caps=np.array([stock.sum()-39,13,13,13])
    pred=stock[:,None]*caps[None,:]/caps.sum()
    result=exchange_stock.condition(pred,stock,caps,bound)
    assert result[4,0]==0 and result[4,2]>=2
    np.testing.assert_allclose(result.sum(0),caps,atol=1e-6)
    np.testing.assert_allclose(result.sum(1),stock,atol=1e-6)
    assert np.min(result)>=0

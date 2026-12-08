"""A kong in hand is insufficient: bind the current RX replacement draw."""
import copy
from types import SimpleNamespace
import pytest


def native():
    return {'our_seat': 2, 'round': 8, 'current_turn': 2, 'hand_initialized': True,
            'hand_tiles': [0x21,0x21,0x23,0x24,0x25,0x27,0x28,0x29],
            'player_melds': {2: [('碰',3,0,[3]*3,0),('杠',8,2,[8]*4,0)]}, 'suspected_won': []}


def frame(wmsg=36, player=2, card=0x28, direction='rx'):
    raw = bytearray(36);raw[:2] = (36).to_bytes(2,'little');raw[2:4] = wmsg.to_bytes(2,'little');raw[7]=24
    raw[26:28] = player.to_bytes(2,'little');raw[28]=card
    return {'raw':bytes(raw),'direction':direction,'ssl':'0x11'}


def decoder(snapshot=None, replacement=True):
    s = snapshot or native()
    return SimpleNamespace(get_snapshot=lambda:copy.deepcopy(s),get_last_send_gang=lambda:replacement)


def tracker():
    from engine.draw_context import CurrentDrawTracker
    return CurrentDrawTracker()


def test_replacement_rx_then_menu_hint_keeps_exact_bound_current_draw():
    t = tracker();d = decoder()
    t.observe(frame(),d)
    proof = t.current(d.get_snapshot())
    assert proof['tile']==16 and proof['seat']==2 and proof['replacement'] is True
    assert proof['hand']==[9,9,11,12,13,15,16,17]
    t.observe(frame(wmsg=59),d)
    assert t.current(d.get_snapshot())==proof
    proof['hand'].clear()
    assert len(t.current(d.get_snapshot())['hand'])==8


@pytest.mark.parametrize('wmsg', [34,35,38,40,203,205,1001])
def test_state_changing_ack_invalidates_even_if_decoder_snapshot_lags(wmsg):
    t=tracker();d=decoder();t.observe(frame(),d);t.observe(frame(wmsg=wmsg),d)
    assert t.current(d.get_snapshot()) is None


@pytest.mark.parametrize('change', ['other_player','ordinary','tx','seat','round','hand','meld','not_turn','won'])
def test_incomplete_stale_or_non_replacement_observations_do_not_certify(change):
    t=tracker();s=native();d=decoder(s);t.observe(frame(),d)
    if change=='other_player':t.observe(frame(player=1),d)
    elif change=='ordinary':t.observe(frame(),decoder(s,False))
    elif change=='tx':t.observe(frame(wmsg=39,direction='tx'),d)
    elif change=='seat':s['our_seat']=1
    elif change=='round':s['round']=9
    elif change=='hand':s['hand_tiles'][0]=0x22
    elif change=='meld':s['player_melds'][2]=[]
    elif change=='not_turn':s['current_turn']=1
    elif change=='won':s['suspected_won']=[2]
    assert t.current(s) is None

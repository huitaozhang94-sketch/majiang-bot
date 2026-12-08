from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'),str(ROOT/'engine')]
import pytest
from live_advice import stock_evidence
from training.environment import tile
from training.evening_room_environment import EveningRoomEnvironment


def board():
    history = {str(s):[tile(10),tile(11),tile(12)] for s in (1,2,3)}
    return dict(hand=[tile(c) for c in [*range(9),18,19,20,21,22]], my_index=0, melds=[],
                opponent_melds={}, river=sum(history.values(),[]), discards=history, won_players=[],
                is_my_turn=True,game_over=False,present_seats=[0,1,2,3],dingque_suit=2,
                dingque_suits={'0':2,'1':0,'2':0,'3':0},
                room_options=EveningRoomEnvironment(0)._known_room_options())


def test_estimates_conserve_each_tile_and_use_only_public_information():
    s=board()
    rows={c:{'unseen':n} for c,n in [(11,1),(13,4),(0,3)]}
    report=stock_evidence.estimate(s,rows)
    assert report['model'] and report['wall_tiles']==46
    for code,row in report['tiles'].items():
        assert row['wall']+sum(row['concealed_by_seat'].values()) == pytest.approx(rows[code]['unseen'])
    assert report['tiles'][0]['wall'] > 2.8
    changed=deepcopy(s)
    changed.update(hands=[[2]*13]*4,wall=[6]*14,allies_hands={'1':[tile(1)]})
    assert stock_evidence.estimate(changed,rows)==report


def test_unknown_rules_inconsistent_inventory_and_non_actionable_turn_are_excluded():
    s=board()
    assert stock_evidence.estimate(dict(s,room_options={}),{11:{'unseen':1}}) is None
    assert stock_evidence.estimate(s,{11:{'unseen':2}}) is None
    assert stock_evidence.estimate(dict(s,hand=s['hand'][:-1],is_my_turn=False),{11:{'unseen':1}}) is None

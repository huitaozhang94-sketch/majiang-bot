"""An explicitly declared simulator dark kong must retain menqing value."""
import copy
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
from training import public_win_search as S,runner
import decision_value as V

COMPLETE=[0,1,2,3,4,5,6,7,8,13,13]
def cards(tiles):return [{'suit':t//9,'rank':t%9+1} for t in tiles]


def obs(kind='an'):
    return {'available':['discard'],'state':{
        'my_index':0,'hand':cards(COMPLETE),'dingque_suit':2,'dingque_suits':[2]*4,
        'melds':[cards([17]*4)],'meld_kinds':[kind],
        'opponent_melds':[[cards([17]*4)],[],[],[]],
        'opponent_meld_kinds':[[kind],[],[],[]],
        'discards':[[],[],[],[]],'river':[],'remaining_tiles':40,'won_players':[]}}


def test_search_canonical_retains_known_dark_kong_menqing():
    raw=obs();before=copy.deepcopy(raw);state=S._canonical_state(raw)
    assert V.winning_value(COMPLETE,1,state)['fan']==16
    assert state['melds'][0]['from_who']==0
    assert raw==before


def test_live_simulator_translation_retains_known_dark_kong_menqing(monkeypatch):
    from srv import decider as C
    captured=[]
    def decide(body):
        captured.append(copy.deepcopy(body['state']))
        return {'action_type':'discard','tile_label':'Tile(wan,1)'}
    monkeypatch.setattr(C,'decide_state',decide)
    assert runner.live_baseline_action(obs(),[{'type':'discard','tile':0}])=={'type':'discard','tile':0}
    assert V.winning_value(COMPLETE,1,captured[0])['fan']==16
    assert captured[0]['melds'][0]['from_who']==0


@pytest.mark.parametrize('kind',['bu','ming','unknown'])
def test_exposed_or_unknown_kong_does_not_get_invented_menqing(kind):
    state=S._canonical_state(obs(kind))
    assert V.winning_value(COMPLETE,1,state)['fan']==8


def test_native_meld_provenance_is_preserved_without_reinterpretation():
    raw=obs();meld={'type':'gang','tiles':cards([17]*4),'from_who':2}
    raw['state']['melds']=[meld]
    state=S._canonical_state(raw)
    assert state['melds']==[meld]
    assert V.winning_value(COMPLETE,1,state)['fan']==8

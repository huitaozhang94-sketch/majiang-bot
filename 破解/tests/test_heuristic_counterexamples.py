"""Turn user-supplied proverbs into checkable conditional examples."""
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import mj_engine as E
import decision_value as V
from training.net_environment import NetBloodBattleEnv


def test_33557_pair_vs_inside_wait_depends_on_real_visible_inventory():
    # Other three groups are already complete and both alternatives legal.
    hand=E.parse_hand('33557条')
    s={'my_index':0,'hand':[V.tile(c) for c in hand],'dingque_suit':1,
       'melds':[{'type':'peng','tiles':[V.tile(t)]*3,'from_who':1} for t in (0,1,2)],
       'river':[V.tile(23)]*3,'room_options':{}}
    inside=list(hand);inside.remove(22)  # discard 5条, wait 6条
    pair=list(hand);pair.remove(24)      # discard 7条, wait 3/5条
    a=V.live_waits(inside,3,s);b=V.live_waits(pair,3,s)
    assert set(a)=={23} and a[23]['count']==1
    # The discarded 7/5 must enter the physical river for each comparison.
    s_pair=dict(s,river=s['river']+[V.tile(24)])
    s_inside=dict(s,river=s['river']+[V.tile(22)])
    a=V.live_waits(inside,3,s_inside);b=V.live_waits(pair,3,s_pair)
    assert sum(x['count'] for x in b.values())==4>sum(x['count'] for x in a.values())


def test_last_two_players_have_fewer_selfdraw_payers_not_an_automatic_big_hand_bonus():
    four=NetBloodBattleEnv(4);two=NetBloodBattleEnv(4)
    four._value=lambda *a,**k:4;two._value=lambda *a,**k:4
    two.winners=[2,3]
    four._win(0);two._win(0)
    assert four.scores[0]==12 and two.scores[0]==4
    assert two.scores[2:]==[0,0]


def test_clearing_lack_does_not_forbid_a_legal_nonlack_pung():
    env=NetBloodBattleEnv(4);env.dingque[0]=2
    env.hands[0]=[0,0,18]+list(range(1,11))
    assert env._peng_response_allowed(0,0)
    assert not env._peng_response_allowed(0,18)

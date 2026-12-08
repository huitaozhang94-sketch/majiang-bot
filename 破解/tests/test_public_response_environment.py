"""The fourth offered copy can complete both a standard Hu and a direct Kong."""
from collections import Counter
import pytest

from training.public_response_environment import PublicResponseEnvironment


def offered(rival=False, rob=False, empty=False):
    env = PublicResponseEnvironment()
    # 11123万 23445677筒; a fourth 1万 completes 111+123.
    env.hands = [[], [0, 0, 0, 1, 2, 10, 11, 12, 12, 13, 14, 15, 15], [], []]
    if rival:
        # 23万 456万 456筒 789筒 22筒 also wins on the same 1万.
        env.hands[2] = [1,2,3,4,5,12,13,14,15,16,17,10,10]
    env.dingque = [2]*4
    source=0
    if rob:
        env.hands[source].append(0)
    else:
        env.discard_history[source]=[0]
        env.discards[source]=[0]
    remainder = Counter({t:4 for t in range(27)})
    for h in env.hands:
        remainder.subtract(h)
    remainder.subtract(env.discards[source])
    assert min(remainder.values())>=0
    pool = list(remainder.elements())
    for p in (0,2,3):
        size=13-len(env.hands[p])
        env.hands[p].extend(pool[:size])
        del pool[:size]
    env.wall=pool
    if empty:
        env.discards[3].extend(env.wall)
        env.wall=[]
    env.pending=dict(source=source,tile=0,kind='rob' if rob else 'discard')
    env.stage='hu_response'
    env.current_player=1
    env.responses=[2] if rival else []
    assert env.assert_invariants() and env._can_hu(1,0)
    if rival:
        assert env._can_hu(2,0)
    return env


def test_direct_kong_and_pung_menu():
    env=offered()
    assert env.observe()['available']==['hu','peng','gang','guo']
    env.step({'type':'gang','tile':0,'kind':'ming'})
    assert env.melds[1]==[[0]*4] and env.meld_kinds[1]==['ming']
    assert [e['amount'] for e in env.ledger]==[2,1,1]
    assert env.current_player==1 and env.drawn and env.passed_win_values[1] is None
    assert env.assert_invariants()


@pytest.mark.parametrize('kind',['peng','gang'])
def test_other_ron_has_priority_no_kong_payment(kind):
    env=offered(rival=True)
    action={'type':kind,'tile':0}
    if kind=='gang':
        action['kind']='ming'
    next_view=env.step(action)
    assert env.current_player==2 and next_view['available']==['hu','guo']
    assert env.melds[1]==[] and not env.ledger and env.discards[0]==[0]
    assert env.passed_win_values[1] is not None
    env.step({'type':'hu'})
    assert env.winners==[2] and env.melds[1]==[] and env.discards[0]==[0]
    assert [e['reason'] for e in env.ledger]==['hu']
    assert env.assert_invariants()


def test_other_pass_then_peng():
    env=offered(rival=True)
    env.step({'type':'peng','tile':0})
    env.step({'type':'guo'})
    assert env.current_player==1 and env.stage=='discard' and not env.drawn
    assert env.melds[1]==[[0]*3] and env.passed_win_values[1] is not None
    assert env.passed_win_values[2] is not None and env.assert_invariants()


def test_earlier_rival_ron_blocks_pung_and_guo_drops_every_claim():
    env=offered(rival=True)
    env.current_player,env.responses=2,[1]
    env.step({'type':'hu'})
    assert env.current_player==1 and env.ron_winners==[2]
    env.step({'type':'peng','tile':0})
    assert env.melds[1]==[] and env.discards[0]==[0] and env.assert_invariants()
    env=offered(rival=True)
    env.step({'type':'guo'})
    env.step({'type':'guo'})
    assert env.melds[1]==[] and env.stage=='discard' and env.drawn
    assert env.assert_invariants()


def test_rob_or_empty_wall_never_permits_direct_kong():
    env=offered(rob=True)
    assert env.observe()['available']==['hu','guo']
    with pytest.raises(ValueError):
        env.step({'type':'peng','tile':0})
    env=offered(empty=True)
    assert env.observe()['available']==['hu','peng','guo']
    with pytest.raises(ValueError):
        env.step({'type':'gang','tile':0,'kind':'ming'})

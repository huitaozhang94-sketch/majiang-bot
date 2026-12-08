"""Passed-win rules are experiments, never inferred live-room facts."""
import copy
from dataclasses import fields
import hashlib
import json
import pytest
from training.environment import BloodBattleEnv
from training.rules import RulesConfig
from tests import test_training_environment as existing


def rules(mode='until_draw'):
    from training.rules import ProfitRulesConfig
    return ProfitRulesConfig(passed_win=mode)


def fixture(mode='until_draw'):
    # Seat 1 waits on 2 tong. Physical fourth copy sits in seat 2.
    wait=[0,1,2,3,4,5,6,7,8,9,9,9,10]
    env=existing.BranchTests().fixture([[10],wait,[10,10],[]])
    env.rules=rules(mode);env.rules_fingerprint=env.rules.fingerprint()
    return env


def test_default_fingerprint_is_unchanged_and_experiment_is_distinct():
    legacy=RulesConfig()
    packet={f.name:getattr(legacy,f.name) for f in fields(legacy)}
    expected=hashlib.sha256(json.dumps(packet,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert legacy.fingerprint()==expected
    assert rules().fingerprint()!=expected
    assert BloodBattleEnv(3,rules=rules().to_dict()).rules==rules()


def test_passed_ron_survives_peng_and_hand_change_until_own_draw():
    env=fixture();env.step({'type':'discard','tile':10})
    offer=env.observe()['state']['win_offer']
    # Yi tiao long (4) x concealed (2), hand checked.
    assert offer['kind']=='hu' and offer['total_income']==8
    env.step({'type':'guo'})
    assert env.passed_win_values[1]==8
    # Changing the hand does not clear the lock; a peng does not count as draw.
    env.hands[1]=[0,1,2,3,4,5,6,7,8,9,9,9,10]
    env._start_responses(2,10)
    assert env.stage!='hu_response'
    env._draw(1)
    assert env.passed_win_values[1] is None


def test_higher_only_rule_allows_strictly_higher_ron_and_none_reoffers():
    env=fixture('higher_until_draw')
    env.passed_win_values[1]=8
    env._start_responses(0,10)
    assert env.stage!='hu_response'
    env=fixture('higher_until_draw');env.passed_win_values[1]=7
    env._start_responses(0,10)
    assert (env.stage,env.current_player)==('hu_response',1)
    env=fixture('none');env.step({'type':'discard','tile':10});env.step({'type':'guo'})
    env._start_responses(2,10)
    assert (env.stage,env.current_player)==('hu_response',1)


def test_experimental_observation_only_depends_on_own_hand_and_public_state():
    env=fixture();env.step({'type':'discard','tile':10})
    before=env.observe()
    # Change actual unknown allocation, preserving public sizes and stock.
    env.hands[2][0],env.wall[0]=env.wall[0],env.hands[2][0]
    env.wall.reverse();env.hands[2].reverse()
    assert env.observe()==before
    env.reset(3)
    assert env.passed_win_values==[None]*4
    with pytest.raises(ValueError):rules('unverified-room-rule')


def test_peng_does_not_unlock_and_selfdraw_pass_locks_ron():
    wait=[0,0,1,2,3,4,5,6,7,8,9,10,11]
    env=existing.BranchTests().fixture([[0],wait,[],[]])
    env.rules=rules();env.step({'type':'discard','tile':0});env.step({'type':'guo'})
    threshold=env.passed_win_values[1]
    assert threshold is not None and env.stage=='meld_response'
    env.step({'type':'peng','tile':0})
    assert env.passed_win_values[1]==threshold
    env=existing.BranchTests().fixture([wait+[0],[],[],[]]);env.rules=rules()
    env.step({'type':'discard','tile':11})
    assert env.passed_win_values[0] is not None


def test_after_peng_public_phase_does_not_authorize_unearned_selfdraw():
    from training.runner import live_baseline_action
    # Captured real simulator seed60213, at a structurally complete hand just
    # after peng. There was no draw, so only discards are legal.
    hand=[2,3,3,3,4,4,5,6]
    env=existing.BranchTests().fixture([[],hand,[],[]],melds=[[],[[8]*3,[26]*3],[],[]])
    env.current_player=1;env.drawn=False;env.dingque=[0,1,0,1];env.rules=rules('higher_until_draw')
    obs=env.observe();actions=env.legal_actions()
    assert obs['state'].get('has_drawn') is False
    action=live_baseline_action(obs,actions)
    assert action in actions and action['type']=='discard'

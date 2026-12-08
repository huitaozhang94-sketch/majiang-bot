"""Complete-action inputs retain lost fans, dead stock and public-only scope."""
import copy
import math
import pytest
from training.payout_labels import public_observation
from test_full_action_targets import physical_root
from test_terminal_targets import physical_ready_root


def test_an_kong_keeps_closed_bonus_but_loses_seven_pairs_eligibility():
    from training import full_action_features as F
    env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17]);obs=public_observation(env)
    an=F.features(obs,{'type':'gang','tile':4,'kind':'an'})
    discard=F.features(obs,{'type':'discard','tile':17})
    named=dict(zip(F.FEATURE_NAMES,an));old=dict(zip(F.FEATURE_NAMES,discard))
    assert named['shape_mean_closed']==1 and named['shape_mean_seven_pairs_eligible']==0
    assert old['shape_mean_seven_pairs_eligible']==1
    assert named['replacement_pending']==1 and named['conditional_on_no_rob']==0
    assert all(math.isfinite(v) and 0<=v<=1 for v in an+discard)


def test_ming_kong_and_peng_are_separate_from_free_discard_and_preserve_input():
    from training import full_action_features as F
    env=physical_root([4,4,4,0,1,2,8,9,10,11,15,16,17],stage='meld_response',offered=4)
    obs=public_observation(env);before=copy.deepcopy(obs)
    peng=dict(zip(F.FEATURE_NAMES,F.features(obs,{'type':'peng','tile':4})))
    gang=dict(zip(F.FEATURE_NAMES,F.features(obs,{'type':'gang','tile':4,'kind':'ming'})))
    assert peng['required_followup_discard']==1 and gang['required_followup_discard']==0
    assert peng['shape_mean_closed']==gang['shape_mean_closed']==0
    assert peng['conditional_kong_units_div6']==0 and gang['conditional_kong_units_div6']==pytest.approx(4/6)
    assert obs==before


def test_complete_action_features_do_not_resurrect_fifth_copy_waits():
    from training import full_action_features as F
    obs=public_observation(physical_ready_root(dead=True))
    values=dict(zip(F.FEATURE_NAMES,F.features(obs,{'type':'discard','tile':12})))
    assert values['shape_mean_live_copies_div108']==0


def test_features_ignore_simulator_quote_and_reject_hidden_wall():
    from training import full_action_features as F
    obs=public_observation(physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16]));action={'type':'discard','tile':1}
    before=F.features(obs,action);obs['state']['win_offer']={'total_income':999}
    assert F.features(obs,action)==before
    obs['state']['wall']=[1]
    with pytest.raises(ValueError,match='non-public'):F.features(obs,action)


def test_replacement_draw_consumes_wall_before_other_players_take_their_turns():
    from training import full_action_features as F
    from training.action_successors import public_state
    obs=public_observation(physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17]))
    s,_=public_state(obs);s['remaining_tiles']=4
    assert F.draw_window(s,True)==1  # Replacement, then three opponents exhaust the wall.
    s['remaining_tiles']=5
    assert F.draw_window(s,True)==2
    s['won_players']=[2,3];s['remaining_tiles']=2
    assert F.draw_window(s,True)==1
    s['remaining_tiles']=0
    with pytest.raises(ValueError):F.draw_window(s,True)

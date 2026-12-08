import math
from pathlib import Path
import sys
from unittest.mock import patch
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import strategy_value as S


def value(outs,fan):return {'waits':{4:{'count':outs,'fan':fan}},'wait_value':outs*fan}


def test_exit_credit_is_paid_only_on_the_modeled_first_hit():
    v=value(4,2);base=S.ready_value(v,63,4)
    chance=S.ready_value(value(4,1),63,4)
    assert S.ready_value(v,63,4,exit_credit=.5)==pytest.approx(base+.5*chance)
    assert v==value(4,2)


def test_zero_credit_is_exact_legacy_behavior_and_no_fan_changes():
    v=value(7,8);v['self_draw_base_wait_value']=7*4
    assert S.ready_value(v,63,4,exit_credit=0)==S.ready_value(v,63,4)
    assert v['wait_value']==56 and v['self_draw_base_wait_value']==28


@pytest.mark.parametrize('outs,pool,draws',[(0,63,4),(4,0,4),(4,63,0)])
def test_dead_waits_or_no_time_have_no_exit_reward(outs,pool,draws):
    assert S.ready_value(value(outs,2),pool,draws,exit_credit=1)==0


@pytest.mark.parametrize('credit',[-1,math.nan,math.inf,10,True])
def test_invalid_exit_credit_rejected(credit):
    with pytest.raises(ValueError):S.ready_value(value(4,2),63,4,exit_credit=credit)


def test_small_pattern_premium_can_lose_to_wider_exit_without_flattening_large_hands():
    narrow=value(4,2);wide={'waits':{1:{'count':1,'fan':4},4:{'count':4,'fan':4},7:{'count':2,'fan':4}},'wait_value':28}
    # Separate illustration: large-value narrow waits still outrank trivial
    # width advantages; exit credit is not "always choose the most copies".
    assert S.ready_value(value(3,16),63,4,exit_credit=.5)>S.ready_value(value(7,1),63,4,exit_credit=.5)
    assert S.ready_value(value(4,2),63,4,exit_credit=.5)<S.ready_value(value(7,8/7),63,4,exit_credit=.5)

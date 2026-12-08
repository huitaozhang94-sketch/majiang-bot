import pytest
from training import net_cash_policy as P


def test_only_net29_is_the_business_target():
    assert not P.goal_met(29,100)
    assert P.goal_met(29,101)
    assert P.goal_met(128,442)
    assert not P.goal_met(128,441)


def test_selection_uses_cash_not_extra_hu_or_fire_rewards():
    assert P.choose([0.,3.,2.],baseline_index=0)==1
    assert P.choose([0.,-3.,-2.],baseline_index=0)==0


def test_positive_oof_cash_is_not_rejected_by_auxiliary_metrics():
    cohort={'root_net_delta':.2,'root_hu_delta':-.1,'root_fire_delta':.1}
    assert P.training_candidate(cohort)
    cohort['root_net_delta']=-.2
    assert not P.training_candidate(cohort)


def test_unknown_or_invalid_measurement_cannot_satisfy_goal():
    for games,net in ((0,101),(True,101),(29,float('nan')),(29,None)):
        with pytest.raises(ValueError):P.goal_met(games,net)

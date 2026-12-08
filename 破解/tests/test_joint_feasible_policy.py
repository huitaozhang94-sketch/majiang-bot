import pytest
from test_joint_multiobjective import event_rows


def test_cash_cannot_buy_lower_hu_or_more_dealin():
    from training.joint_feasible_policy import select_index
    # Highest cash loses Hu, second raises deal-in; only third is feasible.
    heads=[[0,20,10,3],[0,-.01,.2,.01],[0,-.1,.01,-.01]]
    assert select_index(heads,baseline_index=0,kind='discard_ev',allowed_kinds=['discard_ev'],event_margin=0.,min_cash=0.)==3
    assert select_index(heads,baseline_index=0,kind='discard_ev',allowed_kinds=['discard_ev'],event_margin=.02,min_cash=0.)==0
    assert select_index(heads,baseline_index=0,kind='discard_ev',allowed_kinds=['discard_ev'],event_margin=0.,min_cash=4.)==0


def test_ron_cannot_be_enabled_and_invalid_scores_reject():
    from training.joint_feasible_policy import select_index
    kw=dict(baseline_index=0,kind='ron_offer',allowed_kinds=['own_kong'],event_margin=0.,min_cash=0.)
    assert select_index([[0,99],[0,1],[0,-1]],**kw)==0
    with pytest.raises(ValueError):select_index([[0,99],[0,1],[0,-1]],**dict(kw,allowed_kinds=['ron_offer']))
    with pytest.raises(ValueError):select_index([[0,float('nan')],[0,1],[0,-1]],**kw)
    with pytest.raises(ValueError):select_index([[1,99],[0,1],[0,-1]],**kw)


def test_all_roots_kept_in_denominator_when_scope_disabled():
    from training import joint_multiobjective as M,joint_feasible_policy as F
    rows=event_rows();model=M.fit(rows,l2=100.)
    _,hands=F.evaluate(rows,model,allowed_kinds=(),event_margin=0.,min_cash=0.)
    assert len(hands)==1
    assert hands['one-game'][0]==hands['one-game'][1]==hands['one-game'][3]==hands['one-game'][4]==0

import pytest
from test_joint_selector import scene


def wrapper(ron=False):
    obs,legal,base=scene(ron)
    base.update(kind='native-relative-nonlinear-risk-policy-v1',training_eligible=True,predictor={},
        policy={'scope':'nonwin','mode':'guard','event_margin':0.},allowed_kinds=['discard_ev','own_kong','meld_response'])
    return obs,legal,base


def test_zero_event_adapter_preserves_object_before_any_parsing():
    from training.event_selector import EventResearchSelector
    base={'type':'discard','tile':4}
    assert EventResearchSelector({},enabled=True).select({},[],base)['action'] is base


def test_event_adapter_retains_hu_choices_and_manual_decision():
    from training.event_selector import EventResearchSelector
    obs,legal,model=wrapper(True);base=legal[0]
    r=EventResearchSelector(model,1.,enabled=True).select(obs,legal,base,manual_plan={'mode':'auto'})
    assert r['action'] is None and r['requires_manual_confirmation'] and r['native_action'] is base and r['legal_actions']==legal
    r=EventResearchSelector(model,1.,enabled=True,simulate_manual_choices=True).select(obs,legal,base,manual_plan={'mode':'auto'})
    assert r['action'] is base


def test_event_adapter_honors_human_plan_complete_pool_and_prediction_constraints(monkeypatch):
    from training import event_selector as E
    obs,legal,model=wrapper();base=legal[0];selector=E.EventResearchSelector(model,1.,enabled=True)
    assert selector.select(obs,legal,base,manual_plan={'mode':'seven_pairs'})['action'] is base
    assert selector.select(obs,legal[1:],base,manual_plan={'mode':'auto'})['action'] is base
    def heads(model,vectors,baseline_index):
        n=len(vectors);out=[[0.]*n for _ in range(3)]
        out[0][1]=20;out[1][1]=-.1;out[2][1]=-.1
        out[0][2]=3;out[1][2]=.01;out[2][2]=-.01
        return out
    monkeypatch.setattr(E.B,'predict_pool',heads)
    r=selector.select(obs,legal,base,manual_plan={'mode':'auto'})
    assert r['action']==legal[2] and r['event_scores_are_calibrated_probabilities'] is False


def test_any_candidate_error_reverts_entire_pool(monkeypatch):
    from training import event_selector as E
    obs,legal,model=wrapper();base=legal[0]
    def fail(*args):raise ValueError('unsupported candidate')
    monkeypatch.setattr(E.J,'features',fail)
    r=E.EventResearchSelector(model,1.,enabled=True).select(obs,legal,base,manual_plan={'mode':'auto'})
    assert r['action'] is base and r['status']=='whole_pool_fallback'

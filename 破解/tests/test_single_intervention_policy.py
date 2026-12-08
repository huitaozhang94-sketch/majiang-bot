import copy
from training import single_intervention_policy as P
import test_net_research_selector as F


def setup(monkeypatch,kind='discard_ev'):
    root=F.fixture(kind,'ready' if kind=='discard_ev' else None);base=root['baseline_action'];other=next(a for a in root['pool'] if a!=base)
    F.set_cash(monkeypatch,root['pool'],other,base);model=F.model();model['minimum_predicted_gain']=2.
    s=P.SingleInterventionSelector(model,expected_source='a'*64,enabled=True,simulate_manual_choices=kind!='ron_offer')
    return s,root,base,other


def test_only_one_changed_decision_per_confirmed_hand_and_retries_stay_stable(monkeypatch):
    s,root,base,other=setup(monkeypatch);args=dict(controls=F.S.N.CONTROLS,manual_plan={'mode':'auto'})
    assert s.select(root['observation'],root['pool'],base,**args)['action'] is base
    s.reset_history()
    assert s.select(root['observation'],root['pool'],base,**args)['action']==other
    assert s.select(root['observation'],root['pool'],base,**args)['action']==other
    new=copy.deepcopy(root['observation']);new['state']['remaining_tiles']-=1
    assert s.select(new,root['pool'],base,**args)['action'] is base
    s.reset_history()
    assert s.select(new,root['pool'],base,**args)['action']==other


def test_manual_win_retries_stay_manual_then_next_offer_returns_to_native(monkeypatch):
    s,root,base,other=setup(monkeypatch,'ron_offer');s.reset_history();args=dict(controls=F.S.N.CONTROLS,manual_plan={'mode':'auto'})
    first=s.select(root['observation'],root['pool'],base,**args)
    assert first['action'] is None and first['advice_action']==other
    again=s.select(root['observation'],root['pool'],base,**args)
    assert again['action'] is None and again['advice_action']==other
    new=copy.deepcopy(root['observation']);new['state']['remaining_tiles']-=1
    final=s.select(new,root['pool'],base,**args)
    assert final['action'] is None and final['advice_action']==base and final['requires_manual_confirmation']


def test_manual_route_change_cannot_replay_pending_learned_advice(monkeypatch):
    s,root,base,other=setup(monkeypatch);s.reset_history();args=dict(controls=F.S.N.CONTROLS)
    assert s.select(root['observation'],root['pool'],base,manual_plan={'mode':'auto'},**args)['action']==other
    assert s.select(root['observation'],root['pool'],base,manual_plan={'mode':'flush'},**args)['action'] is base


def test_permission_or_terminal_change_cannot_replay_executable_win_advice(monkeypatch):
    s,root,base,other=setup(monkeypatch,'ron_offer');s.simulate_manual_choices=True;s.reset_history()
    args=dict(controls=F.S.N.CONTROLS,manual_plan={'mode':'auto'})
    assert s.select(root['observation'],root['pool'],base,**args)['action']==other
    s.simulate_manual_choices=False
    assert s.select(root['observation'],root['pool'],base,**args)['action'] is None
    s.reset_history();s.simulate_manual_choices=True
    assert s.select(root['observation'],root['pool'],base,**args)['action']==other
    terminal=copy.deepcopy(root['observation']);terminal['state']['game_over']=True
    assert s.select(terminal,root['pool'],base,**args)['advice_action']==base

"""Research Hu/pass advice must not become a default automatic pass."""
import hashlib
import json
from test_terminal_features import observation


def model_for(obs):
    return {'context':{'room':'178644','passed_win_rule':'none',
        'options_sha256':hashlib.sha256(json.dumps(obs['state']['room_options'],sort_keys=True,separators=(',',':')).encode()).hexdigest()}}


def start_hand(selector,obs):
    selector.select(dict(obs,available=['huanpai']),[{'type':'huanpai'}],{'type':'huanpai'})


def test_zero_weight_never_calls_the_feature_model(monkeypatch):
    from training import terminal_selector as S
    monkeypatch.setattr(S,'public_pool',lambda *a:(_ for _ in ()).throw(AssertionError('must not evaluate')))
    obs=observation(ron=True);selector=S.ResearchSelector(None,0,enabled=True,simulate_manual_choices=True)
    baseline={'type':'hu'}
    assert selector.select(obs,[baseline,{'type':'guo'}],baseline)['action']==baseline


def test_default_ron_advice_emits_no_automatic_hu_or_pass(monkeypatch):
    from training import terminal_selector as S
    obs=observation(ron=True);selector=S.ResearchSelector(model_for(obs),1,enabled=True)
    start_hand(selector,obs)
    monkeypatch.setattr(S.R,'predict_pool',lambda m,x:[-1.,1.])
    result=selector.select(obs,[{'type':'hu'},{'type':'guo'}],{'type':'hu'})
    assert result['action'] is None and result['preferred_action']=={'type':'guo'}
    assert result['requires_manual_confirmation'] is True


def test_explicit_simulation_can_decline_only_once_per_observed_hand(monkeypatch):
    from training import terminal_selector as S
    obs=observation(ron=True);selector=S.ResearchSelector(model_for(obs),1,enabled=True,simulate_manual_choices=True)
    monkeypatch.setattr(S.R,'predict_pool',lambda m,x:[-1.,1.])
    legal=[{'type':'hu'},{'type':'guo'}]
    assert selector.select(obs,legal,legal[0])['action']==legal[0]
    start_hand(selector,obs)
    assert selector.select(obs,legal,legal[0])['action']==legal[1]
    assert selector.select(obs,legal,legal[0])['action']==legal[0]


def test_public_ready_pool_matches_the_known_two_live_discard_choices():
    from training.terminal_selector import public_pool
    obs=observation();legal=[{'type':'discard','tile':t['suit']*9+t['rank']-1} for t in obs['state']['hand']]
    # Real legal menus have one action per tile type.
    legal=[dict(t) for t in {tuple(sorted(a.items())) for a in legal}]
    assert sorted(public_pool(obs,legal),key=lambda a:a['tile'])==[{'type':'discard','tile':12},{'type':'discard','tile':15}]


def test_manual_advice_uses_the_same_conservative_mixture_as_simulation(monkeypatch):
    from training import terminal_selector as S
    obs=observation(ron=True);selector=S.ResearchSelector(model_for(obs),.5,enabled=True)
    start_hand(selector,obs);original=S.hashlib.sha256
    class MaximumToken:
        def digest(self):return b'\xff'*32
    def hash_value(value):
        return MaximumToken() if all(k in value for k in (b'"actions"',b'"baseline"',b'"x"')) else original(value)
    monkeypatch.setattr(S.hashlib,'sha256',hash_value)
    monkeypatch.setattr(S.R,'predict_pool',lambda m,x:[-1.,1.])
    r=selector.select(obs,[{'type':'hu'},{'type':'guo'}],{'type':'hu'})
    assert r['action'] is None and r['preferred_action']=={'type':'hu'}
    assert r['unmixed_preferred_action']=={'type':'guo'}


def test_new_round_without_observed_exchange_does_not_reuse_old_pass_history(monkeypatch):
    import copy
    from training import terminal_selector as S
    obs=observation(ron=True);selector=S.ResearchSelector(model_for(obs),1,enabled=True,simulate_manual_choices=True)
    start_hand(selector,obs);new=copy.deepcopy(obs);new['state']['round_number']=2
    monkeypatch.setattr(S.R,'predict_pool',lambda m,x:[-1.,1.])
    r=selector.select(new,[{'type':'hu'},{'type':'guo'}],{'type':'hu'})
    assert r['action']=={'type':'hu'} and r['status']=='unknown_own_pass_history'


def test_reconnect_reset_and_mixed_exchange_menu_do_not_grant_hand_history(monkeypatch):
    from training import terminal_selector as S
    obs=observation(ron=True);selector=S.ResearchSelector(model_for(obs),1,enabled=True,simulate_manual_choices=True)
    start_hand(selector,obs);selector.reset_history()
    monkeypatch.setattr(S.R,'predict_pool',lambda m,x:[-1.,1.])
    legal=[{'type':'hu'},{'type':'guo'}]
    r=selector.select(dict(obs,available=['huanpai','hu','guo']),legal,legal[0])
    assert r['action']==legal[0] and r['status']=='unknown_own_pass_history'

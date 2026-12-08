from collections import Counter
import pytest
from training import confirmed_ron_policy as P


def policy(monkeypatch,permission):
    p=P.OfflineConfirmedRonPolicy.__new__(P.OfflineConfirmedRonPolicy);p.simulate_manual_choices=permission
    p.model={};p.expected_source='a'*64;p.stats=Counter()
    monkeypatch.setattr(P.RecordedNativePolicy,'__call__',lambda self,obs,legal:{'type':'hu'})
    return p


def test_enabled_execution_requires_explicit_offline_permission_and_failed_reset_disables(monkeypatch):
    p=policy(monkeypatch,False)
    with pytest.raises(ValueError):p.begin_episode(0,1,enabled=True)
    assert not p.enabled and p.hero is None
    p.simulate_manual_choices=True;p.begin_episode(0,1,enabled=True)
    assert p.enabled
    with pytest.raises(ValueError):p.begin_episode(7,1,enabled=True)
    assert not p.enabled and p.hero is None


def test_only_one_learned_pass_then_native_continuation(monkeypatch):
    p=policy(monkeypatch,True);p.begin_episode(0,1,enabled=True)
    monkeypatch.setattr(P.B,'recommend',lambda *a,**k:{'status':'test_manual_advice','applicable':True,
        'action':None,'execution_authorized':False,'human_confirmation_required':True,'suggested_action':{'type':'guo'}})
    obs={'state':{'my_index':0}};legal=[{'type':'hu'},{'type':'guo'}]
    assert p(obs,legal)=={'type':'guo'}
    assert p(obs,legal)=={'type':'hu'} and p.stats['learned_pass']==1

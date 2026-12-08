import copy
import json
from pathlib import Path
from training import net_research_selector as S

ROOT=Path(__file__).resolve().parents[1]
def fixture(kind,ready=None):
    for seed in range(830000,830016):
        data=json.loads((ROOT/'diagnostics/20261117-recorded-profile/games'/f'{seed}.json').read_text(encoding='utf8'))
        for root in data['roots']:
            if root['kind']==kind and (ready is None or root['readiness']==ready):return root
    raise AssertionError('registered pilot scope missing')


def model():
    return {'kind':S.KIND,'policy':copy.deepcopy(S.POLICY),'producer_source':'a'*64,
        'profile':S.N.PROFILE,'controls':copy.deepcopy(S.N.CONTROLS),'predictor':{}}


def set_cash(monkeypatch,pool,preferred,base):
    monkeypatch.setattr(S.F,'features',lambda obs,a:[0.])
    def predict(model,vectors,*,baseline_index):
        cash=[0.]*len(pool);cash[pool.index(preferred)]=9.
        hu=[-1.]*len(pool);fire=[1.]*len(pool);hu[baseline_index]=fire[baseline_index]=0.
        return [cash,hu,fire]
    monkeypatch.setattr(S.P.M,'predict_pool',predict)


def test_net_choice_can_use_pure_ready_pool_without_auxiliary_veto(monkeypatch):
    root=fixture('discard_ev','ready');pool=root['pool'];base=root['baseline_action'];preferred=next(a for a in pool if a!=base)
    assert S.public_pool(root['observation'],pool)==pool
    set_cash(monkeypatch,pool,preferred,base)
    selector=S.NetResearchSelector(model(),expected_source='a'*64,enabled=True,simulate_manual_choices=True)
    r=selector.select(root['observation'],pool,base,controls=S.N.CONTROLS,manual_plan={'mode':'auto'})
    assert r['action']==preferred and r['status']=='offline_net_cash_choice'


def test_win_advice_is_manual_unless_explicitly_simulated(monkeypatch):
    root=fixture('ron_offer');pool=root['pool'];base=root['baseline_action'];preferred={'type':'guo'}
    set_cash(monkeypatch,pool,preferred,base)
    selector=S.NetResearchSelector(model(),expected_source='a'*64,enabled=True)
    args=dict(controls=S.N.CONTROLS,manual_plan={'mode':'auto'})
    r=selector.select(root['observation'],pool,base,**args)
    assert r['action'] is None and r['advice_action']==preferred and r['requires_manual_confirmation']
    selector.simulate_manual_choices=True
    assert selector.select(root['observation'],pool,base,**args)['action']==preferred


def test_zero_control_preserves_baseline_object_and_incomplete_pool_falls_back():
    root=fixture('discard_ev','ready');base=root['baseline_action'];selector=S.NetResearchSelector(None,expected_source='a'*64,simulate_manual_choices=True)
    args=dict(controls=S.N.CONTROLS,manual_plan={'mode':'auto'})
    assert selector.select(root['observation'],root['pool'],base,**args)['action'] is base
    selector.enabled=True;selector.model=model()
    pool=[a for a in root['pool'] if a!=next(a for a in root['pool'] if a!=base)]
    assert selector.select(root['observation'],pool,base,**args)['action'] is base


def test_manual_route_and_different_big_hand_controls_preserve_native():
    root=fixture('discard_ev','ready');base=root['baseline_action'];selector=S.NetResearchSelector(model(),expected_source='a'*64,enabled=True)
    assert selector.select(root['observation'],root['pool'],base,controls=S.N.CONTROLS,manual_plan={'mode':'flush'})['action'] is base
    controls=copy.deepcopy(S.N.CONTROLS);controls['big_hand']['level']=2
    assert selector.select(root['observation'],root['pool'],base,controls=controls,manual_plan={'mode':'auto'})['action'] is base


def test_incomplete_win_menu_remains_manual_on_every_fallback():
    root=fixture('ron_offer');obs=copy.deepcopy(root['observation']);base={'type':'guo'}
    for offered in ('hu','zimo','tang'):
        obs['available']=[offered,'guo']
        for enabled in (False,True):
            selector=S.NetResearchSelector(model(),expected_source='a'*64,enabled=enabled)
            result=selector.select(obs,[base],base,controls=S.N.CONTROLS,manual_plan={'mode':'auto'})
            assert result['action'] is None and result['requires_manual_confirmation']

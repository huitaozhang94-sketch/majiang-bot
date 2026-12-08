import numpy as np
from training import net_margin_policy as P


def test_margin_uses_cash_units_only():
    assert P.choose([0.,.7,3.],baseline_index=0,minimum_gain=1.)==2
    assert P.choose([0.,.7,3.],baseline_index=0,minimum_gain=4.)==0


def test_zero_margin_reproduces_first_net_policy():
    rng=np.random.default_rng(19)
    for _ in range(30):
        cash=rng.normal(size=8);cash[3]=0.
        assert P.choose(cash,baseline_index=3,minimum_gain=0.)==P.BASE.choose(cash,baseline_index=3)


def test_margin_layer_keeps_win_advice_manual(monkeypatch):
    import test_net_research_selector as F
    root=F.fixture('ron_offer');pool=root['pool'];base=root['baseline_action'];other={'type':'guo'}
    F.set_cash(monkeypatch,pool,other,base)
    def predict(model,vectors,*,baseline_index):
        values=[0.]*len(pool);values[pool.index(other)]=3.;return [values,[0.]*len(pool),[0.]*len(pool)]
    monkeypatch.setattr(P.M,'predict_pool',predict)
    model=F.model();model['minimum_predicted_gain']=4.
    selector=P.MarginNetResearchSelector(model,expected_source='a'*64,enabled=True)
    result=selector.select(root['observation'],pool,base,controls=F.S.N.CONTROLS,manual_plan={'mode':'auto'})
    assert result['action'] is None and result['advice_action']==base and result['requires_manual_confirmation']


def test_reused_validation_runner_uses_net_goal_and_local_binding():
    import importlib.util
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-recorded-profile/evaluate_net_margin.py'
    spec=importlib.util.spec_from_file_location('_test_margin_runner_contract',path);runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
    runner.T.register()
    assert runner.E.goal_met({'candidate':{'total_net':442}},128)
    assert (runner.T.OUT/'dataset-binding-64.json').exists()

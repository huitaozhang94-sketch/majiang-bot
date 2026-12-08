"""Experimental pressure adapter must preserve controls and fail as a pool."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'srv'))
spec=importlib.util.spec_from_file_location('payout_adapter_tests',ROOT/'diagnostics/20261117-payout-risk/payout_policy.py')
A=importlib.util.module_from_spec(spec);spec.loader.exec_module(A)


def test_zero_weight_leaves_original_functions_and_fallback_never_partially_replaces(monkeypatch):
    import defense as D
    sentinel=lambda *args,**kwargs:{1:.8,2:.3}
    pressure=lambda *args,**kwargs:({1:7,2:8},{})
    monkeypatch.setattr(D,'danger_table',sentinel)
    c=SimpleNamespace(S=SimpleNamespace(loss_pressure=pressure))
    adapter=A.PayoutPolicy(c,{})
    adapter.set_weight(0)
    assert D.danger_table is sentinel and c.S.loss_pressure is pressure
    def features(state,tile):
        if tile==2:raise ValueError('unsupported alternative')
        return {'x':[1.]+[0.]*23,'hard_zero':False}
    monkeypatch.setattr(A.P,'public_features',features)
    adapter.set_weight(.5)
    try:
        assert D.danger_table({'my_index':0},0,[1,2])=={1:.8,2:.3}
        assert c.S.loss_pressure({'my_index':0},0,[1,2],{})==({1:7,2:8},{})
        assert adapter.stats['fallback_pools']==2
    finally:adapter.set_weight(0)


def test_feature_extraction_sees_original_danger_and_physical_zero_survives(monkeypatch):
    import defense as D
    original=lambda *a,**k:{1:.8}
    monkeypatch.setattr(D,'danger_table',original)
    c=SimpleNamespace(S=SimpleNamespace(loss_pressure=lambda *a:({},{})))
    adapter=A.PayoutPolicy(c,{})
    def features(state,tile):
        assert D.danger_table(state,0,[1])=={1:.8}
        return {'x':[1.]+[0.]*23,'hard_zero':True}
    monkeypatch.setattr(A.P,'public_features',features)
    monkeypatch.setattr(A.P,'predict',lambda model,features:[{'expected_loss':0.,'conditional_loss':32.,'probability':0.}])
    adapter.set_weight(1)
    try:
        assert D.danger_table({'my_index':0},0,[1])=={1:0.}
        assert c.S.loss_pressure({'my_index':0},0,[1],{})[0]=={1:0.}
        assert not adapter.busy
    finally:adapter.set_weight(0)

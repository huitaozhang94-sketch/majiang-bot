import io
import json
from training import recorded_native_profile as P


def test_recorded_controls_are_sent_without_mutating_legacy_teacher(monkeypatch):
    old=json.dumps(P.N.CONTROLS,sort_keys=True)
    policy=P.RecordedNativePolicy.__new__(P.RecordedNativePolicy)
    policy.p=type('Pipe',(),{'stdin':io.StringIO(),'stdout':io.StringIO(json.dumps({'response':{'action_type':'guo'}})+'\n')})()
    monkeypatch.setattr(P.N,'_canonical_state',lambda obs:obs['state'])
    monkeypatch.setattr(P.N,'map_live_action',lambda reply,legal:legal[0])
    legal=[{'type':'guo'}]
    assert policy({'state':{'my_index':0},'available':['guo'],'room':'178644'},legal)==legal[0]
    body=json.loads(policy.p.stdin.getvalue())
    assert body['big_hand']=={'level':1,'step_penalty':.6,'min_draws':6}
    assert body['manual_hu'] is True and body['use_rl'] is False
    assert body['manual_plan']=={'mode':'auto','suit':None}
    assert json.dumps(P.N.CONTROLS,sort_keys=True)==old


def test_worker_error_never_becomes_a_training_pass(monkeypatch):
    policy=P.RecordedNativePolicy.__new__(P.RecordedNativePolicy)
    policy.p=type('Pipe',(),{'stdin':io.StringIO(),'stdout':io.StringIO('{"error":"failed"}\n')})()
    monkeypatch.setattr(P.N,'_canonical_state',lambda obs:obs['state'])
    import pytest
    with pytest.raises(ValueError,match='failed'):
        policy({'state':{},'available':['guo']},[{'type':'guo'}])

import copy
from types import SimpleNamespace
import os
from pathlib import Path
import subprocess
import sys

from test_incumbent_cash_improvement import fixture


def test_native_rank_keeps_installed_action_when_improvement_is_zero():
    from live_advice.incumbent_own_actions import IncumbentOwnTurnCashAdvice
    from training import evening_action_model as M
    I,data,text,digest,legal,features=fixture()
    for row in data:row['world_cash']=[0,0,0]
    model=I.fit(data,reference_json=text,reference_sha256=digest)
    incumbent,_=I.validate(model)
    adapter=IncumbentOwnTurnCashAdvice.__new__(IncumbentOwnTurnCashAdvice)
    adapter.features=SimpleNamespace(features=features)
    adapter.model,adapter.incumbent,adapter.learner,adapter.ridge=model,incumbent,I,M
    public=dict(state=dict(my_index=0,stage='discard',is_my_turn=True))
    chosen,scores=adapter.rank(public,legal,legal[1])
    assert chosen==legal[0] and scores==[0.,0.]


def test_native_incumbent_bridge_preserves_prompt_manual_hu_and_fallback_contracts():
    script=r'''
from pathlib import Path
import copy,json,sys
root=Path.cwd();sys.path[:0]=[str(root/'srv'),str(root/'engine'),str(root)]
from live_advice.evening_room_scoring import install
install()
import decider
from live_advice.incumbent_own_actions import IncumbentOwnTurnCashAdvice
from live_advice.evening_own_actions import OwnTurnCashAdvice
from training import incumbent_cash_improvement as I,evening_action_model as M
from training.recorded_native_profile import CONTROLS
from training.combined_pass_environment import RESPONSE_SEMANTICS
import hashlib
path=root/'artifacts/evening-own-turn-v1/model.json';raw=path.read_bytes();incumbent=json.loads(raw)
model=copy.deepcopy(incumbent)
model.update(kind=I.KIND,baseline_anchor=I.ANCHOR,continuation_policy=I.POLICY,baseline_for_labels=I.POLICY,
    reference_model_json=raw.decode('utf8'),reference_model_sha256=hashlib.sha256(raw).hexdigest(),
    weights=[0.]*len(model['weights']),fitting_mode='formal',
    training_provenance=dict(collector_source_sha256='test-only-collector',source_sha256='test-only-fit',
        all_terminal_branches_replayed=True,old_native_continuation_labels_reused=False),
    test_only=True,production_enabled=False)
record=json.loads((root/'diagnostics/20261117-evening16/source_snapshots/decide_20261117.jsonl').read_text(encoding='utf8').splitlines()[2775])
case=json.loads((root/'diagnostics/20261117-evening-net-iteration/added-kong-public-root.json').read_text(encoding='utf8'))
body=dict(copy.deepcopy(CONTROLS),**{k:copy.deepcopy(v) for k,v in record['body'].items() if k not in CONTROLS})
body['state'].update(copy.deepcopy(case['case']['observation']))
body['state'].update(passed_win_rule='higher_until_draw',response_semantics=RESPONSE_SEMANTICS)
body['manual_plan']=dict(mode='auto',suit=None,generation=1,scope_id='incumbent-native-test');body['diagnostic']=True
def make(core=decider.decide_state):return IncumbentOwnTurnCashAdvice(core,model,decider,'test-only-collector','test-only-fit')
adapter=make();response=adapter(copy.deepcopy(body));info=response['analysis']['own_turn_cash_status']
assert info['status']=='active',response
assert info['cash_score_anchor']=='frozen_installed_incumbent' and info['reference_model_sha256']==model['reference_model_sha256']
logical=copy.deepcopy(body)
for name in ['pending_tile','current_tile','pending_source','pending_kind']:logical['state'][name]=None
logical['available']=['discard','gang'];logical['state']['pending_actions']=['discard','gang']
vectors=[adapter.features.features(logical,a) for a in info['legal_actions']]
inc_scores=M.predict_pool(incumbent,vectors,baseline_index=info['legal_actions'].index(info['baseline_action']))
best=max(range(len(inc_scores)),key=inc_scores.__getitem__)
expected=info['legal_actions'][best] if inc_scores[best]>1e-10 else info['baseline_action']
assert info['selected_action']==expected and all(s==0 for s in info['relative_cash_scores'])
assert 'wait_inventory' in response['analysis']
assert '相对原生候选' not in response['analysis']['explanation']
queued=make();queued.rank=lambda observation,legal,baseline:({'type':'discard','tile':5},[0.]*len(legal))
first=queued(copy.deepcopy(body));assert first['action_type']=='guo',first
after=copy.deepcopy(body);after['available']=['discard'];after['state']['pending_actions']=['discard'];after['state']['has_drawn']=False
second=queued(after);assert second['action_type']=='discard' and second['tile_label']=='Tile(wan,6)',second
assert second['analysis']['own_turn_cash_status']['phase']=='after_native_pass'
manual=copy.deepcopy(body);manual['manual_plan']['mode']='seven_pairs'
assert make()(manual)['analysis']['own_turn_cash_status']['status']=='configuration_mismatch'
assert make(lambda body:{'action_type':'zimo','analysis':{}})(body)=={'action_type':'zimo','analysis':{}}
for p,f in [('wrong','test-only-fit'),('test-only-collector','wrong')]:
 try:IncumbentOwnTurnCashAdvice(decider.decide_state,model,decider,p,f)
 except ValueError:pass
 else:raise AssertionError('foreign provenance accepted')
broken=make()
def unavailable(*args):raise ValueError('Missing public inputs for experimental scoring')
broken.rank=unavailable
recovered=broken(copy.deepcopy(body))
old_source=incumbent['training_provenance']['collector_source_sha256']
old=OwnTurnCashAdvice(decider.decide_state,incumbent,decider,old_source)(copy.deepcopy(body))
assert (recovered['action_type'],recovered.get('tile_label'))==(old['action_type'],old.get('tile_label'))
assert recovered['analysis']['incumbent_improvement_status']['status']=='fallback_incumbent'
print('zero advantage, complete pool, native Kong/pass, manual routes, human Hu and incumbent fallback verified')
'''
    result=subprocess.run([sys.executable,'-B','-c',script],cwd=Path(__file__).parents[1],
        env=dict(os.environ,PYTHONUTF8='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'),
        capture_output=True,text=True,encoding='utf8',errors='replace',timeout=90)
    assert result.returncode==0,result.stdout+result.stderr

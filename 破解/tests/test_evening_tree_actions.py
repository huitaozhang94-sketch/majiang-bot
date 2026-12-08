from pathlib import Path
import os
import subprocess
import sys


def test_formal_tree_native_entry_and_manual_permissions():
    script=r'''
from pathlib import Path
import copy,json,sys
root=Path.cwd();sys.path[:0]=[str(root/'srv'),str(root/'engine'),str(root)]
from live_advice.evening_room_scoring import install
install()
import decider
from live_advice.evening_tree_actions import TreeOwnTurnCashAdvice
from training import evening_action_tree as tree
from training.recorded_native_profile import CONTROLS
from training.combined_pass_environment import RESPONSE_SEMANTICS
model=json.loads((root/'diagnostics/20261118-evening-paired-tree/fit/formal/models/tree-1.json').read_text(encoding='utf8'))
producer=model['training_provenance']['collector_source_sha256'];fitting=model['source_sha256']
record=json.loads((root/'diagnostics/20261117-evening16/source_snapshots/decide_20261117.jsonl').read_text(encoding='utf8').splitlines()[2775])
case=json.loads((root/'diagnostics/20261117-evening-net-iteration/added-kong-public-root.json').read_text(encoding='utf8'))
body=dict(copy.deepcopy(CONTROLS),**{k:copy.deepcopy(v) for k,v in record['body'].items() if k not in CONTROLS})
body['state'].update(copy.deepcopy(case['case']['observation']))
body['state'].update(passed_win_rule='higher_until_draw',response_semantics=RESPONSE_SEMANTICS)
body['manual_plan']=dict(mode='auto',suit=None,generation=1,scope_id='tree-native-test');body['diagnostic']=True
def make(core=decider.decide_state):return TreeOwnTurnCashAdvice(core,model,decider,producer,fitting)
adapter=make();response=adapter(copy.deepcopy(body));info=response['analysis']['own_turn_cash_status'];assert info['status']=='active',response
logical=copy.deepcopy(body)
for name in ['pending_tile','current_tile','pending_source','pending_kind']:logical['state'][name]=None
logical['available']=['discard','gang'];logical['state']['pending_actions']=['discard','gang']
vectors=[adapter.features.features(logical,a) for a in info['legal_actions']]
scores=tree.predict_pool(model,vectors,baseline_index=info['legal_actions'].index(info['baseline_action']))
assert scores==info['relative_cash_scores']
best=max(range(len(scores)),key=scores.__getitem__)
expected=info['legal_actions'][best] if scores[best]>0 else info['baseline_action']
assert info['selected_action']==expected
assert 'wait_inventory' in response['analysis'] and 'explanation' in response['analysis']
queued=make()
queued.rank=lambda observation,legal,baseline:({'type':'discard','tile':5},[0.]*len(legal))
first=queued(copy.deepcopy(body));assert first['action_type']=='guo',first
after=copy.deepcopy(body);after['available']=['discard'];after['state']['pending_actions']=['discard'];after['state']['has_drawn']=False
second=queued(after);assert second['action_type']=='discard' and second['tile_label']=='Tile(wan,6)',second
assert second['analysis']['own_turn_cash_status']['phase']=='after_native_pass'
manual=copy.deepcopy(body);manual['manual_plan']['mode']='seven_pairs'
assert make()(manual)['analysis']['own_turn_cash_status']['status']=='configuration_mismatch'
assert make(lambda body:{'action_type':'zimo','analysis':{}})(body)=={'action_type':'zimo','analysis':{}}
for p,f in [('wrong',fitting),(producer,'wrong')]:
 try:TreeOwnTurnCashAdvice(decider.decide_state,model,decider,p,f)
 except ValueError:pass
 else:raise AssertionError('foreign tree provenance accepted')
print('formal tree ranking, native Kong/pass/discard, manual route and human Hu permissions verified')
'''
    result=subprocess.run([sys.executable,'-B','-c',script],cwd=Path(__file__).parents[1],
        env=dict(os.environ,PYTHONIOENCODING='utf8',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'),
        capture_output=True,text=True,encoding='utf8',errors='replace',timeout=90)
    assert result.returncode==0,result.stdout+result.stderr

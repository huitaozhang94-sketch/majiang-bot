from pathlib import Path
import os
import subprocess
import sys


def test_actual_native_kong_pass_discard_path_and_manual_overrides():
    script = r'''
import copy,json,sys
from pathlib import Path
root=Path.cwd()
sys.path[:0]=[str(root/'srv'),str(root/'engine'),str(root)]
from live_advice.evening_room_scoring import install
install()
import decider
from live_advice.evening_own_actions import OwnTurnCashAdvice
from training.recorded_native_profile import CONTROLS
from training.combined_pass_environment import RESPONSE_SEMANTICS
model=json.loads((root/'diagnostics/20261118-evening-action-unit/fit/pilot/models/l2-30.json').read_text(encoding='utf8'))
producer=model['training_provenance']['collector_source_sha256']
record=json.loads((root/'diagnostics/20261117-evening16/source_snapshots/decide_20261117.jsonl').read_text(encoding='utf8').splitlines()[2775])
case=json.loads((root/'diagnostics/20261117-evening-net-iteration/added-kong-public-root.json').read_text(encoding='utf8'))
body=dict(copy.deepcopy(CONTROLS),**{k:copy.deepcopy(v) for k,v in record['body'].items() if k not in CONTROLS})
body['state'].update(copy.deepcopy(case['case']['observation']))
body['state'].update(passed_win_rule='higher_until_draw',response_semantics=RESPONSE_SEMANTICS)
body['manual_plan']=dict(mode='auto',suit=None,generation=1,scope_id='native-cash-test')
body['diagnostic']=True
adapter=OwnTurnCashAdvice(decider.decide_state,model,decider,producer)
real=adapter(copy.deepcopy(body))
assert real['action_type']=='gang',real
assert real['gang_kind']=='bu' and real['tile_label']=='Tile(wan,2)',real
assert real['analysis']['own_turn_cash_status']['status']=='active'
assert 'wait_inventory' in real['analysis'] and 'explanation' in real['analysis']

def choose_discard(observation,legal,baseline):
    action=next(a for a in legal if a=={'type':'discard','tile':5})
    return action,[0.]*len(legal)
adapter.rank=choose_discard
first=adapter(copy.deepcopy(body))
assert first['action_type']=='guo',first
assert first['analysis']['own_turn_cash_status']['selected_action']=={'type':'discard','tile':5}
assert '再打6万' in first['analysis']['explanation']
def forbid_rerank(*args):raise AssertionError('Identical queued menu was ranked twice')
adapter.rank=forbid_rerank
assert adapter(copy.deepcopy(body))['action_type']=='guo'
after=copy.deepcopy(body)
after['available']=['discard']
after['state']['pending_actions']=['discard']
after['state']['has_drawn']=False
second=adapter(after)
assert second['action_type']=='discard' and second['tile_label']=='Tile(wan,6)',second
assert second['analysis']['own_turn_cash_status']['phase']=='after_native_pass'
assert '选择打6万' in second['analysis']['explanation']
assert second['analysis']['own_turn_cash_status']['cash_estimate_is_simulated'] is True
assert second['analysis']['rl']==decider.decide_state(after)['analysis']['rl']
assert second['analysis']['tile_analysis']['Tile(wan,6)']['discard_shanten'] is not None
assert '过' not in second.get('reason','') or '净分' in second['reason']
changed=copy.deepcopy(after)
changed['manual_plan']['generation']=2
adapter.rank=choose_discard
result=adapter(changed)
assert result.get('analysis',{}).get('own_turn_cash_status',{}).get('phase')!='after_native_pass',result
changed=copy.deepcopy(after)
changed['state']['remaining_tiles']-=1
result=adapter(changed)
assert result.get('analysis',{}).get('own_turn_cash_status',{}).get('phase')!='after_native_pass',result

manual=copy.deepcopy(body)
manual['manual_plan']['mode']='seven_pairs'
unavailable=adapter(manual)
assert unavailable['analysis']['own_turn_cash_status']['status']=='configuration_mismatch'
winner=OwnTurnCashAdvice(lambda body:{'action_type':'zimo','analysis':{}},model,decider,producer)
assert winner(body)=={'action_type':'zimo','analysis':{}}
print('native adapter normal entry, queued pass/discard, stale generation, inventory changes and manual win bypass passed')
'''
    result = subprocess.run([sys.executable, '-B', '-c', script], cwd=Path(__file__).resolve().parents[1],
                            env=dict(os.environ, PYTHONIOENCODING='utf8', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1'),
                            text=True, encoding='utf8', errors='replace', capture_output=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr

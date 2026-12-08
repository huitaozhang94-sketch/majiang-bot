from pathlib import Path
import os
import subprocess
import sys


def test_real_ron_features_and_native_human_confirmation_contract():
    script = r'''
import copy,importlib.util,json,sys
from pathlib import Path
root=Path.cwd()
spec=importlib.util.spec_from_file_location('ron_advice_native_fixture',root/'diagnostics/20261118-evening-ron-unit/collect.py')
collector=importlib.util.module_from_spec(spec);spec.loader.exec_module(collector)
runtime=collector.initialize()
import decider
from live_advice.evening_ron_advice import EveningRonCashAdvice
from training.recorded_native_profile import CONTROLS
from training.public_win_search import _canonical_state
from training import evening_ron_model as learner
source=runtime['driver'].load(root/'diagnostics/20261118-evening-ron-unit/source-manifest.json')
rules=runtime['driver'].digest(runtime['driver'].load(root/'diagnostics/20261118-evening-ron-unit/protocol.json')['rules'])
model=runtime['driver'].load(root/'diagnostics/20261118-evening-ron-unit/fit/pilot/model.json')
game=runtime['driver'].load(root/'diagnostics/20261118-evening-ron-unit/games/898000.json')
public=next(item['observation'] for item in game['roots'] if item['actor']==0)
def body(observation):
    result=dict(copy.deepcopy(CONTROLS),state=_canonical_state(observation),
                available=observation['available'],room=observation.get('room'),diagnostic=True,device_id='test')
    result['manual_plan']=dict(mode='auto',suit=None,generation=1,scope_id='ron-native-test')
    return result
opening=body(runtime['observe'](runtime['Environment'](898000)))
offer=body(public)
budget=learner.context.public_budget(public)
group=learner.context.group(budget,model['config'])
model['values'][group]=2.
adapter=EveningRonCashAdvice(decider.decide_state,model,decider,source['source_sha256'],rules)
adapter(opening)
actual=adapter(copy.deepcopy(offer))
assert actual['action_type']=='hu',actual
advice=actual['analysis']['win_cash_advice']
assert advice['suggested_action']=={'type':'guo'},advice
assert advice['human_confirmation_required'] is True and advice['execution_authorized'] is False
assert advice['predicted_future_cash_delta']==2.
assert actual['analysis']['win_cash_status']['enabled']
again=adapter(copy.deepcopy(offer))
assert again['analysis']['win_cash_advice']==advice
later=copy.deepcopy(offer)
later['state']['discards'].setdefault('0',[]).append({'suit':0,'rank':1})
assert 'win_cash_advice' not in adapter(later)['analysis']

unknown=EveningRonCashAdvice(decider.decide_state,model,decider,source['source_sha256'],rules)
unknown_result=unknown(copy.deepcopy(offer))
assert 'win_cash_advice' not in unknown_result['analysis']
assert unknown_result['analysis']['win_cash_status']['reason_code']=='untracked_hand'
disabled=EveningRonCashAdvice(decider.decide_state,model,decider,source['source_sha256'],rules)
disabled(opening)
manual=copy.deepcopy(offer);manual['manual_hu']=False
disabled_result=disabled(manual)
assert 'win_cash_advice' not in disabled_result['analysis']
assert disabled_result['analysis']['win_cash_status']['reason_code']=='configuration_mismatch'
changed=EveningRonCashAdvice(decider.decide_state,model,decider,source['source_sha256'],rules)
changed(opening)
manual=copy.deepcopy(offer);manual['manual_plan']['mode']='seven_pairs'
assert 'win_cash_advice' not in changed(manual)['analysis']
wrong=EveningRonCashAdvice(decider.decide_state,model,decider,source['source_sha256'],rules)
wrong(opening)
manual=copy.deepcopy(offer);manual['state']['room_options']['byChaHuaZhuXianZhi']=0
assert 'win_cash_advice' not in wrong(manual)['analysis']
print('native Hu preserved, public Ron estimate, repeated offer, later offer, missing opening, manual controls and room rules passed')
'''
    result = subprocess.run([sys.executable, '-B', '-c', script], cwd=Path(__file__).resolve().parents[1],
                            env=dict(os.environ, PYTHONIOENCODING='utf8', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1'),
                            text=True, encoding='utf8', errors='replace', capture_output=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr

from pathlib import Path
import os
import subprocess
import sys


def test_new_families_match_training_features_and_preserve_native_human_hu():
    script = r'''
import copy, importlib.util, json, sys
from pathlib import Path
root=Path.cwd()
spec=importlib.util.spec_from_file_location('v2_ron_native_fixture',root/'diagnostics/20261118-evening-ron-unit/collect.py')
collector=importlib.util.module_from_spec(spec);spec.loader.exec_module(collector)
runtime=collector.initialize()
import decider
from training import evening_ron_exact as exact, evening_ron_continuous as continuous
from training.recorded_native_profile import CONTROLS
from training.public_win_search import _canonical_state
from live_advice.evening_ron_advice_v2 import EveningRonCashAdviceV2
driver=runtime['driver']
source=driver.load(root/'diagnostics/20261118-evening-ron-unit/source-manifest.json')['source_sha256']
rules=driver.digest(driver.load(root/'diagnostics/20261118-evening-ron-unit/protocol.json')['rules'])
game=driver.load(root/'diagnostics/20261118-evening-ron-unit/games/898000.json')
public=next(item['observation'] for item in game['roots'] if item['actor']==0)
row=next(row for row in game['rows'] if row['actor']==0)
context=exact.fit([row],['898000'],exact.CONFIGS[0],source_sha256=source,rules_sha256=rules)
group=exact.context.group(row['public_budget'],context['config'])
context['values'][group]=2.;context['rational_values'][group]=[2,1]
ridge=continuous.fit([row],['898000'],l2=3,source_sha256=source,rules_sha256=rules)
ridge['weights']=[2.]+[0.]*(len(continuous.FEATURE_NAMES)-1)

def body(observation, scope):
    result=dict(copy.deepcopy(CONTROLS),state=_canonical_state(observation),
        available=copy.deepcopy(observation['available']),room=observation.get('room'),diagnostic=True,device_id='native-v2-probe')
    result['manual_plan']=dict(mode='auto',suit=None,generation=1,scope_id=scope)
    return result

for index, model in enumerate([context,ridge]):
    scope='v2-first-ron-'+str(index)
    opening=body(runtime['observe'](runtime['Environment'](898000)),scope)
    offer=body(public,scope)
    adapter=EveningRonCashAdviceV2(decider.decide_state,model,decider,source,rules)
    adapter(opening)
    actual=adapter(copy.deepcopy(offer))
    assert actual['action_type']=='hu', actual
    advice=actual['analysis']['win_cash_advice']
    assert advice['suggested_action']=={'type':'guo'}, advice
    assert advice['human_confirmation_required'] and not advice['execution_authorized']
    assert advice['predicted_future_cash_delta']==2.
    assert advice['public_features']==runtime['budget'].public_budget(public)
    assert advice['public_vector_sha256']==driver.digest(continuous.features.features(public,{'type':'hu'}))
    assert advice==adapter(copy.deepcopy(offer))['analysis']['win_cash_advice']
    sys.path.insert(0,str(root/'native_ui'))
    import native_manual_control
    from manual_control_test_helpers import Action
    session=native_manual_control.ManualControl()
    session.action_class=Action
    context=session.observe(offer['state'],offer['available'])
    action=Action('hu')
    session.received(action,context,actual['analysis'])
    assert session.take(action) is None
    token=session.snapshot()['offer']['token']
    assert session.choose('guo',token)
    assert session.take(action).type=='guo'
    assert session.take(action) is None
    confirm_hu=native_manual_control.ManualControl()
    confirm_hu.action_class=Action
    context=confirm_hu.observe(offer['state'],offer['available'])
    original_hu=Action('hu')
    confirm_hu.received(original_hu,context,actual['analysis'])
    assert confirm_hu.choose('hu',confirm_hu.snapshot()['offer']['token'])
    assert confirm_hu.take(original_hu) is original_hu
    assert confirm_hu.take(original_hu) is None
    manual=copy.deepcopy(offer);manual['manual_hu']=False
    assert 'win_cash_advice' not in adapter(manual)['analysis']
    route=copy.deepcopy(offer);route['manual_plan']['mode']='seven_pairs'
    assert 'win_cash_advice' not in adapter(route)['analysis']
    later=copy.deepcopy(offer)
    later['state']['river'].append({'seat':1,'tile':{'suit':0,'rank':1}})
    assert 'win_cash_advice' not in adapter(later)['analysis']
    fresh=EveningRonCashAdviceV2(decider.decide_state,model,decider,source,rules)
    assert fresh(offer)['analysis']['win_cash_status']['reason_code']=='untracked_hand'
print('both native model families, exact public vectors, first-offer scope, and human confirmation passed')
'''
    result = subprocess.run([sys.executable, '-B', '-c', script], cwd=Path(__file__).resolve().parents[1],
                            env=dict(os.environ, PYTHONIOENCODING='utf8', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1'),
                            text=True, encoding='utf8', errors='replace', capture_output=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr

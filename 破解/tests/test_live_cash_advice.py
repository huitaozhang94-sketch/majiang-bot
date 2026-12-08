import copy
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine'),str(ROOT)]
import decider
from live_advice.adapter import ManualCashAdvice
from training import confirmed_ron_budget as B
from training.public_win_search import _canonical_state


def fixture():
    f=ROOT/'diagnostics/20261117-confirmed-hu-value'
    model=json.loads((f/'combined-cash-model-v1/model.json').read_text(encoding='utf8'))
    for path in (f/'combined-response-v2/games').glob('*.json'):
        for root in json.loads(path.read_text(encoding='utf8'))['roots']:
            obs=root['observation']
            if B.predict(obs,model)['suggested_action']=={'type':'guo'}:
                body=dict(copy.deepcopy(B.P.CONTROLS),state=_canonical_state(obs),room=obs['room'],
                    available=obs['available'],diagnostic=True,device_id='offline-cash-advice-test')
                body['manual_plan'].update(generation=1,scope_id='offline-cash-advice-hand')
                return model,body
    raise AssertionError('a trained positive cash-advice fixture is required')


def test_live_advice_keeps_validated_hu_and_both_human_choices():
    model,body=fixture();adapter=ManualCashAdvice(decider.decide_state,model,model['producer_source'],decider)
    base=decider.decide_state(body);assert base['action_type']=='hu'
    assert 'win_cash_advice' not in adapter(body)['analysis']  # unknown prior hand history
    opening=copy.deepcopy(body);opening['available']=['dingque'];adapter(opening)
    # A session first observed mid-hand stays Native until a new hand scope.
    body['manual_plan']['scope_id']='new-offline-hand';opening['manual_plan']['scope_id']='new-offline-hand';adapter(opening)
    result=adapter(body);advice=result['analysis']['win_cash_advice']
    assert advice['suggested_action']=={'type':'guo'} and advice['action'] is None
    assert advice['human_confirmation_required'] and not advice['execution_authorized']
    stripped=copy.deepcopy(result);stripped['analysis'].pop('win_cash_advice');stripped['analysis']['explanation']=base['analysis']['explanation']
    assert stripped==base
    assert adapter(body)['analysis']['win_cash_advice']==advice
    changed=copy.deepcopy(body);changed['state']['discards']['0'].append({'suit':'wan','rank':9})
    assert 'win_cash_advice' not in adapter(changed)['analysis']


def test_permission_or_manual_route_change_never_replays_cached_advice():
    model,body=fixture();adapter=ManualCashAdvice(decider.decide_state,model,model['producer_source'],decider)
    opening=copy.deepcopy(body);opening['available']=['dingque'];adapter(opening)
    assert 'win_cash_advice' in adapter(body)['analysis']
    disabled=copy.deepcopy(body);disabled['manual_hu']=False
    assert 'win_cash_advice' not in adapter(disabled)['analysis']
    changed=copy.deepcopy(body);changed['manual_plan'].update(generation=2,mode='seven_pairs')
    assert 'win_cash_advice' not in adapter(changed)['analysis']
    assert 'win_cash_advice' not in adapter(body)['analysis']

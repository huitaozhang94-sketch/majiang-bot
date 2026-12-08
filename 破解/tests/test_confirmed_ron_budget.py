import copy
import json
from pathlib import Path
from training import confirmed_ron_budget as B


def obs():
    f=Path('diagnostics/20261117-confirmed-hu-value/games/830001.json')
    result=copy.deepcopy(json.loads(f.read_text(encoding='utf8'))['roots'][0]['observation'])
    result['state']['response_semantics']=B.RESPONSE_SEMANTICS  # known room constant, no hidden state
    return result


def test_budget_uses_public_stock_and_ignores_simulator_win_offer_oracle():
    o=obs();x=B.public_budget(o);o['state']['win_offer']={'total_income':10000000}
    assert B.public_budget(o)==x
    assert 0<=x['uniform_four_draw_feature']<=1 and x['offer_multiplier']>0
    assert x['unseen_wait_copies']>=0


def test_cash_advice_never_authorizes_hu_or_guo_even_after_scope_failure():
    o=obs();source='a'*64;budget=B.public_budget(o);key=B.group(budget,'coarse',False)
    model={'kind':B.KIND,'producer_source':source,'passed_win_rule':B.PASSED_RULE,'response_semantics':B.RESPONSE_SEMANTICS,'granularity':'coarse',
        'capacity_split':False,'minimum_predicted_gain':0.,'values':{key:5.}}
    legal=[{'type':'hu'},{'type':'guo'}];args=dict(expected_source=source,controls=B.P.CONTROLS,manual_plan={'mode':'auto','suit':None})
    r=B.recommend(o,legal,{'type':'hu'},model,**args)
    assert r['applicable'] and r['suggested_action']=={'type':'guo'}
    assert r['action'] is None and r['human_confirmation_required'] and not r['execution_authorized']
    args['manual_plan']={'mode':'seven_pairs','suit':None}
    r=B.recommend(o,legal,{'type':'hu'},model,**args)
    assert not r['applicable'] and r['suggested_action']=={'type':'hu'} and r['action'] is None and r['human_confirmation_required']
    args['manual_plan']={'mode':'auto','suit':None};o['state']['passed_win_rule']='none'
    r=B.recommend(o,legal,{'type':'hu'},model,**args)
    assert not r['applicable'] and r['action'] is None and r['human_confirmation_required']

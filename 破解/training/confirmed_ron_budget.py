"""Public cash-model features and manual-only Hu/pass advice.

The uniform-stock ratio is a feature, never a claimed live self-draw chance.
Cash labels include actual simulated opponents, payments and passed-Hu rules.
This module never sends an executable Guo/Hu action or consumes human consent.
"""
import copy
import math
from . import terminal_features as H,recorded_native_profile as P
from .combined_pass_environment import RESPONSE_SEMANTICS

KIND='confirmed-higher-ron-cash-table-v1'
PASSED_RULE='higher_until_draw'


def public_budget(observation):
    if (not isinstance(observation,dict) or not isinstance(observation.get('state'),dict)
        or observation['state'].get('passed_win_rule')!=PASSED_RULE
        or observation['state'].get('response_semantics')!=RESPONSE_SEMANTICS):raise ValueError('both confirmed public response rules required')
    x=dict(zip(H.FEATURE_NAMES,H.features(observation,{'type':'hu'})))
    offer=32*x['context_offer_known_pattern_div32'];active=3*x['context_active_opponents_div3']
    if offer<=0:raise ValueError('positive public Ron value required')
    hit=x['ready_uniform_four_draw_hit'];selfdraw=32*x['ready_mean_capped_selfdraw_div32']
    result={'budget_ratio_feature':hit*selfdraw*active/offer,
        'future_ron_capacity_feature':x['ready_future_ron_local_capacity_fraction'],
        'sequence_companion_support_feature':x['ready_sequence_companion_support'],
        'maximum_peer_threat_feature':x['context_maximum_peer_threat'],
        'unseen_wait_copies':round(x['ready_live_copies_div108']*108),
        'wait_types':round(x['ready_wait_types_div27']*27),'offer_multiplier':offer,
        'uniform_four_draw_feature':hit,'active_opponents':round(active)}
    if not all(type(v) in (int,float) and math.isfinite(v) for v in result.values()):raise ValueError('finite public budget required')
    return result


def group(budget,granularity,capacity_split):
    ratio=budget['budget_ratio_feature']
    if granularity=='coarse':bucket=0 if ratio<=1 else 1 if ratio<=2 else 2
    elif granularity=='fine':bucket=0 if ratio<=.75 else 1 if ratio<=1.5 else 2 if ratio<=2.5 else 3
    else:raise ValueError('known public ratio bins required')
    if type(capacity_split) is not bool:raise ValueError('explicit capacity split required')
    return f'ratio:{bucket}'+(':'+str(int(budget['future_ron_capacity_feature']>=.5)) if capacity_split else '')


def predict(observation,model):
    if (model.get('kind')!=KIND or model.get('passed_win_rule')!=PASSED_RULE
        or model.get('response_semantics')!=RESPONSE_SEMANTICS):raise ValueError('confirmed-rule cash model required')
    budget=public_budget(observation);key=group(budget,model['granularity'],model['capacity_split']);values=model['values'];margin=model['minimum_predicted_gain']
    if (not isinstance(values,dict) or any(type(v) not in (int,float) or not math.isfinite(v) for v in values.values())
        or type(margin) not in (int,float) or not math.isfinite(margin) or margin<0):raise ValueError('finite cash estimates required')
    delta=values.get(key,0.)
    return {'suggested_action':{'type':'guo' if delta>margin else 'hu'},'predicted_future_cash_delta':delta,
        'group':key,'public_features':budget,'probability_calibrated':False}


def recommend(observation,legal,base,model,*,expected_source,controls,manual_plan):
    win=base.get('type') in ('hu','zimo') or any(a.get('type') in ('hu','zimo') for a in legal)
    result={'applicable':False,'action':None,'suggested_action':copy.deepcopy(base),'human_confirmation_required':win,
        'status':'native_advice','execution_authorized':False}
    if base!={'type':'hu'} or not {'hu','guo'}<={a.get('type') for a in legal}:return result
    expected={k:v for k,v in P.CONTROLS.items() if k!='manual_plan'}
    if (not isinstance(expected_source,str) or len(expected_source)!=64 or model.get('producer_source')!=expected_source
        or not isinstance(controls,dict) or any(controls.get(k)!=v for k,v in expected.items())
        or not isinstance(manual_plan,dict) or manual_plan.get('mode')!='auto' or manual_plan.get('suit') is not None):
        result['status']='scope_mismatch_manual_only';return result
    try:r=predict(observation,model)
    except (ValueError,KeyError,TypeError):
        result['status']='incomplete_manual_only';return result
    return dict(result,**r,applicable=True,status='experimental_cash_advice_manual_only')

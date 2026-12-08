"""Research terminal action advantages with explicit public context products."""
from collections import defaultdict
import math
import numpy as np
from . import terminal_return_model as B
from .terminal_features import FEATURE_NAMES as BASE_NAMES
from .terminal_targets import LABEL

KIND='public-context-centered-terminal-ridge-v2'
CONTEXTS=['context_active_opponents_div3','context_remaining_div55',
          'context_own_draw_horizon_div55','context_maximum_peer_threat']
CANDIDATES=['discard_risk_raw_risk','discard_risk_surface','discard_risk_middle',
    'discard_risk_visible','ready_live_copies_div108','ready_pool_wait_fraction',
    'ready_mean_pattern_div32','ready_mean_capped_selfdraw_div32','ready_sequence_companion_support',
    'ready_wait_peer_lack_fraction','ready_future_ron_local_capacity_fraction']
PAIRS=[(c,a) for c in CONTEXTS for a in CANDIDATES]+[
    ('ready_pool_wait_fraction','ready_mean_pattern_div32'),
    ('ready_pool_wait_fraction','ready_wait_peer_lack_fraction'),
    ('ready_pool_wait_fraction','ready_future_ron_local_capacity_fraction'),
    ('ready_mean_pattern_div32','ready_wait_peer_lack_fraction'),
    ('ready_uniform_four_draw_hit','ready_maximum_pattern_div32'),
    ('discard_risk_raw_risk','ready_uniform_four_draw_income_div96'),
    ('discard_risk_surface','ready_uniform_four_draw_income_div96')]
PAIRS += [(c,a) for c in ('context_remaining_div55','context_active_opponents_div3','context_maximum_peer_threat')
          for a in ('ron_sign_ready_pool_wait_fraction','ron_sign_ready_mean_pattern_div32','ron_sign_context_offer_known_pattern_div32')]
FEATURE_NAMES=list(BASE_NAMES)+[a+'*'+b for a,b in PAIRS]+[
    'wait_fraction*pattern*peer_lack','wait_fraction*pattern*local_unusable']


def transform(vectors):
    base=B.inputs(vectors)
    columns=[base[:,BASE_NAMES.index(a)]*base[:,BASE_NAMES.index(b)] for a,b in PAIRS]
    fraction=base[:,BASE_NAMES.index('ready_pool_wait_fraction')]
    pattern=base[:,BASE_NAMES.index('ready_mean_pattern_div32')]
    columns.extend([fraction*pattern*base[:,BASE_NAMES.index('ready_wait_peer_lack_fraction')],
                    fraction*pattern*(1-base[:,BASE_NAMES.index('ready_future_ron_local_capacity_fraction')])])
    return np.column_stack([base,*columns])


def fit(rows,*,l2=10.):
    _,_,_,y,weights,groups=B.arrays(rows)
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('positive ridge penalty required')
    x=transform([r['x'] for r in rows])
    for indices in groups.values():x[indices]-=x[indices].mean(axis=0)
    w=np.linalg.solve(x.T@(weights[:,None]*x)+l2*np.eye(x.shape[1]),x.T@(weights*y))
    if not np.isfinite(w).all():raise ValueError('nonfinite context fit')
    return {'kind':KIND,'label_semantics':LABEL,'base_feature_names':list(BASE_NAMES),
        'feature_names':FEATURE_NAMES,'weights':w.tolist(),'l2':l2,'rows':len(rows),
        'roots':len(groups),'hands':len({r['hand_id'] for r in rows}),
        'target':'root-centered complete future net with public context interactions',
        'weighting':'equal_hand_equal_root_equal_action','production_enabled':False,'real_room_profit_proven':False}


def predict_pool(model,vectors):
    if (model.get('kind')!=KIND or model.get('feature_names')!=FEATURE_NAMES
            or model.get('base_feature_names')!=list(BASE_NAMES) or model.get('label_semantics')!=LABEL):
        raise ValueError('incompatible context model')
    x=transform(vectors);w=np.asarray(model['weights'],dtype=float)
    if len(x)<2 or w.shape!=(len(FEATURE_NAMES),) or not np.isfinite(w).all():raise ValueError('invalid context weights or pool')
    score=x@w;score-=score.mean();return score.tolist()


def metrics(rows,model):
    _,y,_,target,weights,groups=B.arrays(rows);pred=np.empty(len(rows));by_hand=defaultdict(list)
    for (hand,root),indices in groups.items():
        score=predict_pool(model,[rows[i]['x'] for i in indices]);pred[indices]=score
        base=next(i for i in indices if rows[i]['baseline']);base_local=indices.index(base)
        selected=base if max(score)<=score[base_local]+1e-10 else indices[int(np.argmax(score))]
        by_hand[hand].append((y[selected]-y[base],int(selected!=base),max(y[indices])-y[selected]))
    means=np.asarray([np.mean(v,axis=0) for v in by_hand.values()])
    return {'hands':len(by_hand),'roots':len(groups),'rows':len(rows),
        'centered_mse':float(np.average((pred-target)**2,weights=weights)),
        'zero_advantage_mse':float(np.average(target**2,weights=weights)),
        'one_action_then_frozen_policy_root_delta':float(means[:,0].mean()),
        'changed_root_fraction':float(means[:,1].mean()),'oracle_root_regret':float(means[:,2].mean()),
        'scope':'root counterfactual calibration; not full-game policy ROI'}

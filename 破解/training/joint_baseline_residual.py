"""Public paired native-policy improvement; baseline has structural score zero.

This is residual regression, not SPIBB or a guaranteed policy improvement.
The comparison anchor must be the same frozen native public-observation policy
that selected the recorded baseline action before terminal outcomes existed.
"""
from collections import Counter,defaultdict
import math
import numpy as np
from . import full_action_model as M
from . import joint_action_features as J
from .joint_action_features import FEATURE_NAMES as PUBLIC_NAMES,FEATURE_VERSION
from .full_action_features import CONTEXT_NAMES
from .terminal_targets import LABEL

KIND='joint-native-baseline-relative-public-cash-ridge-v1'
BASE_NAMES=['scope_nonwin','scope_ron']+['nonwin_context_'+n for n in CONTEXT_NAMES]+[
    'nonwin_shape_mean_shanten_div6','nonwin_shape_mean_improving_copies_div108','nonwin_shape_mean_live_copies_div108',
    'nonwin_shape_mean_mean_pattern_div32','nonwin_shape_mean_seven_pairs_eligible','nonwin_shape_mean_closed',
    'nonwin_shape_mean_flush_shape_fraction','nonwin_conditional_kong_units_div6','nonwin_proposed_tile_raw_risk',
    'ron_context_active_opponents_div3','ron_context_remaining_div55','ron_context_own_draw_horizon_div55',
    'ron_context_maximum_peer_threat','ron_context_offer_known_pattern_div32','ron_context_rob_kong_offer',
    'ron_ready_live_copies_div108','ron_ready_mean_pattern_div32','ron_ready_mean_capped_selfdraw_div32',
    'ron_ready_wait_peer_lack_fraction','ron_ready_future_ron_local_capacity_fraction']
FEATURE_NAMES=['nonbaseline_bias']+['candidate_minus_baseline_'+n for n in PUBLIC_NAMES[1:]]+['baseline_'+n for n in BASE_NAMES]


def arrays(rows):
    if not rows:raise ValueError('complete joint target cohort required')
    x=J.inputs([r.get('x') for r in rows]);groups=defaultdict(list);hands=defaultdict(set)
    for i,r in enumerate(rows):
        kind=r.get('kind');ron=kind=='ron_offer';action=r.get('action')
        valid=(isinstance(action,dict) and set(action)=={'type'} and action['type'] in ('hu','guo')) if ron else M.valid_action(action,kind) if kind in M.KINDS else False
        if (not isinstance(r.get('hand_id'),str) or not r['hand_id'] or not isinstance(r.get('root_id'),str) or not r['root_id']
            or not valid or bool(x[i,2])!=ron or r.get('label_semantics')!=LABEL or type(r.get('baseline')) is not bool
            or type(r.get('y')) not in (int,float) or not math.isfinite(r['y'])
            or any(type(r.get(k)) is not int or r[k] not in (0,1) for k in ('hu_after_root','dealin_after_root'))):
            raise ValueError('valid joint action/scope/target metadata required')
        key=(r['hand_id'],r['root_id']);groups[key].append(i);hands[r['hand_id']].add(key)
    y=np.asarray([r['y'] for r in rows],dtype=float);cx=x.copy();cy=y.copy();w=np.empty(len(rows))
    for key,idx in groups.items():
        actions=[rows[i]['action'] for i in idx];kind=rows[idx[0]]['kind'];types={a['type'] for a in actions}
        if (len(idx)<2 or len({str(sorted(a.items())) for a in actions})!=len(idx)
            or len({rows[i]['kind'] for i in idx})!=1 or sum(rows[i]['baseline'] for i in idx)!=1
            or any(type(rows[i].get('pool_size')) is not int or rows[i]['pool_size']!=len(idx)
                or rows[i].get('pool_sha256')!=M.pool_digest(actions) for i in idx)):
            raise ValueError('complete unique joint pool and native baseline required')
        if (kind=='ron_offer' and (len(idx)!=2 or types!={'hu','guo'})) or (kind=='meld_response' and not {'peng','guo'}<=types) or (kind=='own_kong' and not {'gang','discard'}<=types):
            raise ValueError('complete scope alternatives required')
        cx[idx]-=x[idx].mean(axis=0);cy[idx]-=y[idx].mean();w[idx]=len(rows)/(len(hands)*len(hands[key[0]])*len(idx))
    return x,y,cx,cy,w,groups


def public_vectors(vectors,baseline_index):
    x=J.inputs(vectors)
    if len(x)<2 or type(baseline_index) is not int or baseline_index not in range(len(x)):
        raise ValueError('explicit native baseline index in complete public pool required')
    if not np.all(x[:,1:3]==x[0,1:3]):
        raise ValueError('one legal action scope per comparison pool required')
    delta=x-x[baseline_index]
    context=x[baseline_index,[PUBLIC_NAMES.index(n) for n in BASE_NAMES]]
    out=np.column_stack([np.ones(len(x)),delta[:,1:],np.tile(context,(len(x),1))])
    out[baseline_index]=0.
    return out


def paired_arrays(rows):
    _,y,_,_,_,groups=arrays(rows);n=len(rows);features=np.empty((n,len(FEATURE_NAMES)))
    target=np.zeros(n);weights=np.zeros(n);baseline_mask=np.zeros(n,dtype=bool)
    hands=Counter(h for h,root in groups);n_alt=n-len(groups)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline']);local=idx.index(base)
        features[idx]=public_vectors([rows[i]['x'] for i in idx],local);target[idx]=y[idx]-y[base];baseline_mask[base]=True
        for i in idx:
            if i!=base:weights[i]=n_alt/(len(hands)*hands[hand]*(len(idx)-1))
    return features,target,weights,groups,baseline_mask


def fit(rows,*,l2=100.):
    x,y,w,groups,baseline=paired_arrays(rows)
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('positive residual ridge penalty required')
    penalty=np.diag([0.]+[l2]*(len(FEATURE_NAMES)-1))
    coefficients=np.linalg.solve(x.T@(w[:,None]*x)+penalty,x.T@(w*y))
    if not np.isfinite(coefficients).all():raise ValueError('nonfinite baseline-relative fit')
    return {'kind':KIND,'label_semantics':LABEL,'feature_version':FEATURE_VERSION,'feature_names':list(FEATURE_NAMES),
        'public_feature_names':list(PUBLIC_NAMES),'weights':coefficients.tolist(),'l2':l2,'rows':len(rows),
        'roots':len(groups),'nonbaseline_rows':int((~baseline).sum()),'replacement_threshold':0.,
        'target':'paired complete future_net(candidate)-future_net(native baseline); native baseline score exactly zero',
        'weighting':'equal hands with roots, roots, nonbaseline alternatives; no penalty on comparison intercept',
        'production_enabled':False,'real_room_profit_proven':False}


def predict_pool(model,vectors,*,baseline_index):
    if (model.get('kind')!=KIND or model.get('label_semantics')!=LABEL or model.get('feature_version')!=FEATURE_VERSION
        or model.get('feature_names')!=FEATURE_NAMES or model.get('public_feature_names')!=PUBLIC_NAMES
        or model.get('replacement_threshold')!=0.):raise ValueError('compatible native-relative model required')
    x=public_vectors(vectors,baseline_index);w=np.asarray(model.get('weights'),dtype=float)
    if w.shape!=(len(FEATURE_NAMES),) or not np.isfinite(w).all():raise ValueError('finite residual weights required')
    score=x@w;score[baseline_index]=0.
    if not np.isfinite(score).all():raise ValueError('nonfinite native-relative prediction')
    return score.tolist()


def root_outcomes(rows,model):
    _,y,_,centered,w_root,groups=arrays(rows);pred=np.empty(len(rows));centered_pred=np.empty(len(rows));by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline'])
        score=predict_pool(model,[rows[i]['x'] for i in idx],baseline_index=idx.index(base));pred[idx]=score
        centered_pred[idx]=np.asarray(score)-np.mean(score)
        selected=base if max(score)<=1e-10 else idx[int(np.argmax(score))]
        by_hand[hand].append([y[selected]-y[base],int(selected!=base),max(y[idx])-y[selected],
            rows[selected]['hu_after_root']-rows[base]['hu_after_root'],rows[selected]['dealin_after_root']-rows[base]['dealin_after_root']])
    return pred,centered_pred,centered,w_root,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}


def metrics(rows,model):
    pred,cp,target,w_root,by_hand=root_outcomes(rows,model);_,pair,w,groups,_=paired_arrays(rows)
    means=np.asarray(list(by_hand.values()))
    return {'hands_with_decision_roots':len(by_hand),'roots':len(groups),'rows':len(rows),
        'paired_mse':float(np.average((pred-pair)**2,weights=w)),
        'zero_improvement_paired_mse':float(np.average(pair**2,weights=w)),
        'centered_mse':float(np.average((cp-target)**2,weights=w_root)),
        'zero_advantage_mse':float(np.average(target**2,weights=w_root)),
        'one_action_then_frozen_policy_root_delta':float(means[:,0].mean()),'changed_root_fraction':float(means[:,1].mean()),
        'oracle_root_regret':float(means[:,2].mean()),'root_future_hu_delta':float(means[:,3].mean()),
        'root_future_dealin_delta':float(means[:,4].mean()),'scope':'paired root diagnosis; not complete-policy net or live probability'}

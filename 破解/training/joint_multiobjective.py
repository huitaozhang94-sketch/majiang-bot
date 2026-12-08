"""Offline cash plus signed Hu/deal-in event regressions for policy selection."""
from collections import defaultdict
import math
import numpy as np
from . import joint_baseline_residual as R

KIND='joint-native-cash-hu-dealin-relative-ridge-v1'
HEADS=['cash_delta','hu_event_delta','dealin_event_delta']


def targets(rows,groups):
    result=np.asarray([[r['y'],r['hu_after_root'],r['dealin_after_root']] for r in rows],dtype=float)
    for idx in groups.values():
        base=next(i for i in idx if rows[i]['baseline']);result[idx]-=result[base].copy()
    return result


def fit(rows,*,l2=100.):
    x,_,w,groups,_=R.paired_arrays(rows)
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('positive ridge penalty required')
    y=targets(rows,groups);penalty=np.diag([0.]+[l2]*(len(R.FEATURE_NAMES)-1))
    coefficients=np.linalg.solve(x.T@(w[:,None]*x)+penalty,x.T@(w[:,None]*y))
    if not np.isfinite(coefficients).all():raise ValueError('nonfinite multiobjective regression')
    return {'kind':KIND,'label_semantics':R.LABEL,'feature_version':R.FEATURE_VERSION,
        'feature_names':list(R.FEATURE_NAMES),'public_feature_names':list(R.PUBLIC_NAMES),'heads':list(HEADS),
        'weights':coefficients.T.tolist(),'l2':l2,'rows':len(rows),'roots':len(groups),'baseline_score':0.,
        'event_scores_are_calibrated_probabilities':False,
        'head_semantics':'paired future cash and signed Hu/deal-in event differences from the frozen native baseline',
        'production_enabled':False,'real_room_profit_proven':False}


def weights(model):
    if (model.get('kind')!=KIND or model.get('label_semantics')!=R.LABEL or model.get('feature_version')!=R.FEATURE_VERSION
        or model.get('feature_names')!=R.FEATURE_NAMES or model.get('public_feature_names')!=R.PUBLIC_NAMES
        or model.get('heads')!=HEADS or model.get('baseline_score')!=0.
        or model.get('event_scores_are_calibrated_probabilities') is not False):raise ValueError('compatible signed-event model required')
    w=np.asarray(model.get('weights'),dtype=float)
    if w.shape!=(3,len(R.FEATURE_NAMES)) or not np.isfinite(w).all():raise ValueError('finite three-head weights required')
    return w


def predict_pool(model,vectors,*,baseline_index):
    x=R.public_vectors(vectors,baseline_index);scores=weights(model)@x.T;scores[:,baseline_index]=0.
    if not np.isfinite(scores).all():raise ValueError('nonfinite signed-event predictions')
    return scores.tolist()


def utility(heads,*,hu_value,fire_value):
    if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (hu_value,fire_value)):
        raise ValueError('nonnegative finite event utility values required')
    h=np.asarray(heads,dtype=float)
    if h.ndim!=2 or h.shape[0]!=3 or h.shape[1]<2 or not np.isfinite(h).all():raise ValueError('complete finite three-head pool required')
    score=h[0]+hu_value*h[1]-fire_value*h[2]
    if not np.isfinite(score).all():raise ValueError('nonfinite policy utility')
    return score.tolist()


def evaluate(rows,model,*,hu_value,fire_value):
    x,_,w,groups,_=R.paired_arrays(rows);target=targets(rows,groups);pred=x@weights(model).T
    by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline'])
        scores=utility(pred[idx].T,hu_value=hu_value,fire_value=fire_value)
        chosen=base if max(scores)<=1e-10 else idx[int(np.argmax(scores))]
        by_hand[hand].append([rows[chosen]['y']-rows[base]['y'],int(chosen!=base),
            max(rows[i]['y'] for i in idx)-rows[chosen]['y'],rows[chosen]['hu_after_root']-rows[base]['hu_after_root'],
            rows[chosen]['dealin_after_root']-rows[base]['dealin_after_root']])
    metrics={}
    for j,name in enumerate(('cash','hu','fire')):
        metrics[name+'_pair_mse']=float(np.average((pred[:,j]-target[:,j])**2,weights=w))
        metrics[name+'_zero_mse']=float(np.average(target[:,j]**2,weights=w))
    return metrics,{h:np.mean(values,axis=0).tolist() for h,values in by_hand.items()}

"""Paired means from three complete continuations, kept distinct from single labels.

Rows are action groups, not three independent training observations. Event
heads predict signed frequency differences; they are not live probabilities.
"""
from collections import Counter,defaultdict
import math
import numpy as np
from . import joint_baseline_residual as R

LABEL='mean3_complete_native_fixed_hands_future_walls_recorded_level1_v1'
KIND='paired-three-wall-cash-hu-fire-ridge-v1'
HEADS=['mean_cash_delta','hu_frequency_delta','dealin_frequency_delta']


def arrays(rows):
    if not rows:raise ValueError('repeated complete labels required')
    R.J.inputs([r.get('x') for r in rows]);groups=defaultdict(list)
    for i,r in enumerate(rows):
        action=r.get('action');kind=r.get('kind');ron=kind=='ron_offer'
        valid=(isinstance(action,dict) and set(action)=={'type'} and action['type'] in ('hu','guo')) if ron else R.M.valid_action(action,kind) if kind in R.M.KINDS else False
        sequence=lambda k:isinstance(r.get(k),list) and len(r[k])==3
        if (not isinstance(r.get('hand_id'),str) or not r['hand_id'] or not isinstance(r.get('root_id'),str) or not r['root_id']
            or r.get('label_semantics')!=LABEL or type(r.get('baseline')) is not bool or not valid
            or bool(r['x'][2])!=ron or not all(sequence(k) for k in ('world_ids','world_cash','world_hu','world_fire'))
            or any(not isinstance(h,str) or len(h)!=64 or any(c not in '0123456789abcdef' for c in h) for h in r['world_ids'])
            or any(type(v) is not int for v in r['world_cash'])
            or any(type(v) is not int or v not in (0,1) for k in ('world_hu','world_fire') for v in r[k])):
            raise ValueError('repeated complete labels with explicit three-wall semantics required')
        groups[(r['hand_id'],r['root_id'])].append(i)
    x=np.empty((len(rows),len(R.FEATURE_NAMES)));y=np.empty((len(rows),3));weights=np.zeros(len(rows))
    hands=Counter(h for h,root in groups);alternatives=len(rows)-len(groups)
    for (hand,root),idx in groups.items():
        kind=rows[idx[0]]['kind'];actions=[rows[i]['action'] for i in idx];types={a['type'] for a in actions}
        if (len(idx)<2 or len({str(sorted(a.items())) for a in actions})!=len(idx) or sum(rows[i]['baseline'] for i in idx)!=1
            or any(rows[i]['kind']!=kind or type(rows[i].get('pool_size')) is not int or rows[i]['pool_size']!=len(idx)
                   or rows[i].get('pool_sha256')!=R.M.pool_digest(actions) for i in idx)):
            raise ValueError('complete unique repeated action pool and one native baseline required')
        if ((kind=='ron_offer' and (len(idx)!=2 or types!={'hu','guo'})) or (kind=='meld_response' and not {'peng','guo'}<=types)
            or (kind=='own_kong' and not {'gang','discard'}<=types)):raise ValueError('complete alternative action scope required')
        if any(rows[i]['world_ids']!=rows[idx[0]]['world_ids'] for i in idx):raise ValueError('same ordered paired worlds required')
        base=next(i for i in idx if rows[i]['baseline']);local=idx.index(base)
        x[idx]=R.public_vectors([rows[i]['x'] for i in idx],local)
        raw=np.asarray([[np.mean(rows[i][k]) for k in ('world_cash','world_hu','world_fire')] for i in idx])
        y[idx]=raw-raw[local].copy()
        for i in idx:
            if i!=base:weights[i]=alternatives/(len(hands)*hands[hand]*(len(idx)-1))
    return x,y,weights,groups


def fit(rows,*,l2=100.):
    x,y,w,g=arrays(rows)
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('positive finite ridge penalty required')
    coefficients=np.linalg.solve(x.T@(w[:,None]*x)+np.diag([0.]+[l2]*(len(R.FEATURE_NAMES)-1)),x.T@(w[:,None]*y))
    if not np.isfinite(coefficients).all():raise ValueError('finite averaged target fit required')
    return {'kind':KIND,'label_semantics':LABEL,'feature_version':R.FEATURE_VERSION,'feature_names':R.FEATURE_NAMES,
        'public_feature_names':R.PUBLIC_NAMES,'heads':HEADS,'weights':coefficients.T.tolist(),'l2':l2,
        'rows':len(rows),'roots':len(g),'worlds_per_root':3,'baseline_score':0.,
        'event_scores_are_calibrated_probabilities':False,'production_enabled':False,'real_room_profit_proven':False}


def matrix(model):
    if (model.get('kind')!=KIND or model.get('label_semantics')!=LABEL or model.get('feature_version')!=R.FEATURE_VERSION
        or model.get('feature_names')!=R.FEATURE_NAMES or model.get('public_feature_names')!=R.PUBLIC_NAMES
        or model.get('heads')!=HEADS or model.get('worlds_per_root')!=3 or model.get('baseline_score')!=0.
        or model.get('event_scores_are_calibrated_probabilities') is not False):raise ValueError('compatible repeated-mean model required')
    w=np.asarray(model.get('weights'),dtype=float)
    if w.shape!=(3,len(R.FEATURE_NAMES)) or not np.isfinite(w).all():raise ValueError('finite three-head weights required')
    return w


def predict_pool(model,vectors,*,baseline_index):
    score=matrix(model)@R.public_vectors(vectors,baseline_index).T;score[:,baseline_index]=0.
    if not np.isfinite(score).all():raise ValueError('finite repeated-mean scores required')
    return score.tolist()


def choose(heads,*,baseline_index,mode):
    h=np.asarray(heads,dtype=float)
    if (h.ndim!=2 or h.shape[0]!=3 or h.shape[1]<2 or not np.isfinite(h).all()
        or type(baseline_index) is not int or baseline_index not in range(h.shape[1])
        or np.any(h[:,baseline_index]!=0)):raise ValueError('complete finite exactly anchored scores required')
    if mode=='guard':
        candidates=[i for i in range(h.shape[1]) if i!=baseline_index and h[0,i]>1e-10 and h[1,i]>=0 and h[2,i]<=0]
        return max(candidates,key=lambda i:h[0,i]) if candidates else baseline_index
    if mode!='utility16_32':raise ValueError('registered averaged policy mode required')
    score=h[0]+16*h[1]-32*h[2];best=int(np.argmax(score))
    return best if score[best]>1e-10 else baseline_index


def evaluate(rows,model,*,allowed_kinds,mode,veto_roots):
    x,target,w,groups=arrays(rows);pred=x@matrix(model).T;by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline']);local=idx.index(base)
        selected=choose(pred[idx].T,baseline_index=local,mode=mode) if rows[base]['kind'] in allowed_kinds else local
        chosen=idx[selected]
        if (hand,root) in veto_roots and rows[chosen]['action']['type'] in ('guo','pass'):chosen=base
        by_hand[hand].append([target[chosen,0],int(chosen!=base),max(target[idx,0])-target[chosen,0],target[chosen,1],target[chosen,2]])
    metrics={key:float(np.average(value,weights=w)) for j,name in enumerate(('cash','hu','fire'))
        for key,value in [(name+'_pair_mse',(pred[:,j]-target[:,j])**2),(name+'_zero_mse',target[:,j]**2)]}
    return metrics,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}

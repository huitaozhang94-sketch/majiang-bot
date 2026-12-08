"""Research full-action advantages from complete future net cash labels."""
from collections import defaultdict
import hashlib
import json
import math
import numpy as np
from .full_action_features import FEATURE_NAMES,FEATURE_VERSION
from .terminal_targets import LABEL

KIND='public-full-action-centered-net-ridge-v2'
KINDS=('discard_ev','own_kong','meld_response')


def pool_digest(actions):
    keys=sorted(json.dumps(a,sort_keys=True,separators=(',',':')) for a in actions)
    return hashlib.sha256(json.dumps(keys,separators=(',',':')).encode()).hexdigest()


def inputs(vectors):
    if (not isinstance(vectors,list) or not vectors
        or any(not isinstance(x,list) or len(x)!=len(FEATURE_NAMES) or x[0]!=1
            or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in x) for x in vectors)):
        raise ValueError('bounded public full-action vectors required')
    return np.asarray(vectors,dtype=float)


def valid_action(action,kind):
    if not isinstance(action,dict):return False
    t=action.get('type');allowed={'discard'} if kind=='discard_ev' else {'discard','gang'} if kind=='own_kong' else {'peng','gang','guo'}
    keys={'type'} if t=='guo' else {'type','tile','kind'} if t=='gang' else {'type','tile'}
    if t not in allowed or set(action)!=keys:return False
    if t!='guo' and (type(action['tile']) is not int or action['tile'] not in range(27)):return False
    if t=='gang' and action['kind'] not in (('ming',) if kind=='meld_response' else ('an','bu')):return False
    return True


def arrays(rows):
    if not rows:raise ValueError('complete full-action target cohort required')
    x=inputs([r.get('x') for r in rows]);groups=defaultdict(list);hands=defaultdict(set)
    for i,r in enumerate(rows):
        if (not isinstance(r.get('hand_id'),str) or not r['hand_id'] or not isinstance(r.get('root_id'),str) or not r['root_id']
            or r.get('kind') not in KINDS or r.get('label_semantics')!=LABEL
            or type(r.get('y')) not in (int,float) or not math.isfinite(r['y']) or type(r.get('baseline')) is not bool
            or type(r.get('hu_after_root')) is not int or r['hu_after_root'] not in (0,1)
            or type(r.get('dealin_after_root')) is not int or r['dealin_after_root'] not in (0,1)
            or not valid_action(r.get('action'),r['kind'])):
            raise ValueError('valid complete-return full-action metadata required')
        key=(r['hand_id'],r['root_id']);groups[key].append(i);hands[r['hand_id']].add(key)
    y=np.asarray([r['y'] for r in rows],dtype=float);cx=x.copy();cy=y.copy();weights=np.empty(len(rows))
    for key,idx in groups.items():
        actions=[rows[i]['action'] for i in idx];types={a['type'] for a in actions}
        digest=pool_digest(actions);kind=rows[idx[0]]['kind']
        if (len(idx)<2 or len({json.dumps(a,sort_keys=True) for a in actions})!=len(idx)
            or len({rows[i]['kind'] for i in idx})!=1 or sum(rows[i]['baseline'] for i in idx)!=1
            or any(type(rows[i].get('pool_size')) is not int or rows[i]['pool_size']!=len(idx)
                   or rows[i].get('pool_sha256')!=digest for i in idx)):
            raise ValueError('complete unique pool with one baseline required')
        if (kind=='meld_response' and not {'peng','guo'}<=types) or (kind=='own_kong' and not {'gang','discard'}<=types):
            raise ValueError('full claim/kong pool alternatives required')
        cx[idx]-=x[idx].mean(axis=0);cy[idx]-=y[idx].mean()
        weights[idx]=len(rows)/(len(hands)*len(hands[key[0]])*len(idx))
    return x,y,cx,cy,weights,groups


def fit(rows,*,l2=100.):
    _,_,x,y,w,groups=arrays(rows)
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('positive regularization required')
    coefficients=np.linalg.solve(x.T@(w[:,None]*x)+l2*np.eye(x.shape[1]),x.T@(w*y))
    if not np.isfinite(coefficients).all():raise ValueError('nonfinite full-action fit')
    return {'kind':KIND,'label_semantics':LABEL,'feature_version':FEATURE_VERSION,'feature_names':list(FEATURE_NAMES),'weights':coefficients.tolist(),
        'l2':l2,'rows':len(rows),'roots':len(groups),'hands_with_decision_roots':len({r['hand_id'] for r in rows}),
        'target':'within-root centered complete future net, including kong/refunds/opponent wins',
        'weighting':'equal_hands_with_roots_equal_roots_equal_actions',
        'production_enabled':False,'real_room_profit_proven':False}


def predict_pool(model,vectors):
    x=inputs(vectors)
    if (len(x)<2 or model.get('kind')!=KIND or model.get('feature_names')!=FEATURE_NAMES
        or model.get('label_semantics')!=LABEL or model.get('feature_version')!=FEATURE_VERSION):
        raise ValueError('compatible full-action pool model required')
    w=np.asarray(model.get('weights'),dtype=float)
    if w.shape!=(len(FEATURE_NAMES),) or not np.isfinite(w).all():raise ValueError('finite compatible weights required')
    scores=x@w;scores-=scores.mean()
    if not np.isfinite(scores).all():raise ValueError('nonfinite full-action prediction')
    return scores.tolist()


def root_outcomes(rows,model):
    _,y,_,target,weights,groups=arrays(rows);pred=np.empty(len(rows));by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        scores=predict_pool(model,[rows[i]['x'] for i in idx]);pred[idx]=scores
        base=next(i for i in idx if rows[i]['baseline'])
        chosen=base if max(scores)<=scores[idx.index(base)]+1e-10 else idx[int(np.argmax(scores))]
        by_hand[hand].append([y[chosen]-y[base],int(chosen!=base),max(y[idx])-y[chosen],
            rows[chosen]['hu_after_root']-rows[base]['hu_after_root'],
            rows[chosen]['dealin_after_root']-rows[base]['dealin_after_root']])
    return pred,target,weights,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}


def metrics(rows,model):
    pred,target,weights,by_hand=root_outcomes(rows,model);means=np.asarray(list(by_hand.values()))
    return {'hands_with_decision_roots':len(by_hand),'roots':len({(r['hand_id'],r['root_id']) for r in rows}),'rows':len(rows),
        'centered_mse':float(np.average((pred-target)**2,weights=weights)),
        'zero_advantage_mse':float(np.average(target**2,weights=weights)),
        'one_action_then_frozen_policy_root_delta':float(means[:,0].mean()),
        'changed_root_fraction':float(means[:,1].mean()),'oracle_root_regret':float(means[:,2].mean()),
        'root_future_hu_delta':float(means[:,3].mean()),'root_future_dealin_delta':float(means[:,4].mean()),
        'scope':'one-root intervention followed by frozen native policy; not full-policy game profit or real win probability'}

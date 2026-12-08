"""Research ridge action advantages from complete same-root terminal returns."""
from collections import defaultdict
import json
import math
import numpy as np
from .terminal_features import FEATURE_NAMES
from .terminal_targets import LABEL

KIND='public-root-centered-terminal-ridge-v1'


def inputs(vectors):
    if not isinstance(vectors,list) or not vectors:raise ValueError('nonempty public vectors required')
    if any(not isinstance(x,list) or len(x)!=len(FEATURE_NAMES) or x[0]!=1
            or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1 for v in x) for x in vectors):
        raise ValueError('bounded public terminal feature vectors required')
    return np.asarray(vectors,dtype=float)


def arrays(rows):
    if not rows:raise ValueError('nonempty terminal target cohort required')
    x=inputs([r.get('x') for r in rows]);groups=defaultdict(list);hands=defaultdict(set)
    for i,r in enumerate(rows):
        if (not isinstance(r.get('hand_id'),str) or not r['hand_id'] or not isinstance(r.get('root_id'),str)
                or not r['root_id'] or r.get('label_semantics')!=LABEL
                or type(r.get('y')) not in (int,float) or not math.isfinite(r['y'])
                or type(r.get('baseline')) is not bool or r.get('kind') not in ('ready_discard','ron_offer')):
            raise ValueError('valid grouped complete-return target required')
        action=r.get('action');kind=r['kind']
        if not isinstance(action,dict):raise ValueError('explicit legal proposal required')
        if kind=='ready_discard':
            if set(action)!={'type','tile'} or action['type']!='discard' or type(action['tile']) is not int or action['tile'] not in range(27):
                raise ValueError('discard action required')
        elif set(action)!={'type'} or action['type'] not in ('hu','guo'):raise ValueError('ron accept/pass required')
        key=(r['hand_id'],r['root_id']);groups[key].append(i);hands[r['hand_id']].add(key)
    centered_x=x.copy();y=np.asarray([r['y'] for r in rows],dtype=float);centered_y=y.copy();weights=np.empty(len(rows))
    for key,indices in groups.items():
        actions=[json.dumps(rows[i]['action'],sort_keys=True) for i in indices]
        if (len(indices)<2 or len(set(actions))!=len(actions) or sum(rows[i]['baseline'] for i in indices)!=1
                or len({rows[i]['kind'] for i in indices})!=1):raise ValueError('complete unique action pool and one baseline per root required')
        if rows[indices[0]]['kind']=='ron_offer' and {rows[i]['action']['type'] for i in indices}!={'hu','guo'}:
            raise ValueError('both ron actions required')
        centered_x[indices]-=x[indices].mean(axis=0);centered_y[indices]-=y[indices].mean()
        weights[indices]=len(rows)/(len(hands)*len(hands[key[0]])*len(indices))
    return x,y,centered_x,centered_y,weights,groups


def fit(rows,*,l2=10.):
    _,_,x,y,w,groups=arrays(rows)
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('fixed positive ridge penalty required')
    a=x.T@(w[:,None]*x)+l2*np.eye(x.shape[1]);b=x.T@(w*y)
    coefficients=np.linalg.solve(a,b)
    if not np.isfinite(coefficients).all():raise ValueError('nonfinite terminal return model')
    return {'kind':KIND,'label_semantics':LABEL,'feature_names':FEATURE_NAMES,'weights':coefficients.tolist(),
        'l2':l2,'rows':len(rows),'roots':len(groups),'hands':len({r['hand_id'] for r in rows}),
        'target':'within-root centered complete future net; no extra immediate penalty',
        'weighting':'equal_hand_equal_root_equal_action','prediction':'relative advantages within the supplied full candidate pool',
        'production_enabled':False,'real_room_profit_proven':False}


def predict_pool(model,vectors):
    x=inputs(vectors)
    if len(x)<2 or model.get('kind')!=KIND or model.get('feature_names')!=FEATURE_NAMES or model.get('label_semantics')!=LABEL:
        raise ValueError('compatible full-pool terminal model required')
    w=np.asarray(model['weights'],dtype=float)
    if w.shape!=(len(FEATURE_NAMES),) or not np.isfinite(w).all():raise ValueError('invalid model weights')
    score=x@w;score-=score.mean()
    return score.tolist()


def metrics(rows,model):
    _,y,x,z,weights,groups=arrays(rows)
    means=defaultdict(list);predictions=np.empty(len(rows))
    for (hand,root),indices in groups.items():
        scores=predict_pool(model,[rows[i]['x'] for i in indices]);predictions[indices]=scores
        baseline=next(i for i in indices if rows[i]['baseline'])
        maximum=max(scores);base_local=indices.index(baseline)
        # Preserve baseline on numerical ties instead of manufacturing changes.
        selected=baseline if maximum<=scores[base_local]+1e-10 else indices[int(np.argmax(scores))]
        means[hand].append((y[selected]-y[baseline],int(selected!=baseline),max(y[indices])-y[selected]))
    grouped=np.asarray([np.mean(values,axis=0) for values in means.values()])
    return {'hands':len(means),'roots':len(groups),'rows':len(rows),
        'centered_mse':float(np.average((predictions-z)**2,weights=weights)),
        'zero_advantage_mse':float(np.average(z**2,weights=weights)),
        'one_action_then_frozen_policy_root_delta':float(grouped[:,0].mean()),
        'changed_root_fraction':float(grouped[:,1].mean()),'oracle_root_regret':float(grouped[:,2].mean()),
        'scope':'root-level counterfactual calibration; not an independent full-game policy profit result'}

"""Native-relative cash ridge and nonlinear paired event trees, offline only."""
from collections import defaultdict
import math
import numpy as np
from . import joint_multiobjective as M,full_action_boost as B,joint_feasible_policy as F,joint_scoped_policy as S
R=M.R
KIND='joint-cash-ridge-paired-event-boost-v1'


def anchor(values,groups,rows):
    out=values.copy()
    for idx in groups.values():
        base=next(i for i in idx if rows[i]['baseline']);out[idx]-=out[base].copy()
    return out


def pseudo(residual,weights,groups,rows):
    result=residual.copy();curvature=weights.copy()
    for idx in groups.values():
        base=next(i for i in idx if rows[i]['baseline']);total=float(weights[idx].sum())
        if total<=0 or weights[base]!=0:raise ValueError('positive paired alternatives and zero-weight baseline required')
        result[base]=-float((weights[idx]*residual[idx]).sum())/total;curvature[base]=total
    return result,curvature


def fit(rows,*,max_depth=2,rounds=40,learning_rate=.1,min_leaf=16,leaf_l2=10.):
    x,_,w,groups,_=R.paired_arrays(rows);target=M.targets(rows,groups)
    if (type(max_depth) is not int or max_depth not in (1,2,3) or type(rounds) is not int or not 1<=rounds<=100
        or type(min_leaf) is not int or min_leaf<2
        or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in (learning_rate,leaf_l2)) or learning_rate>1):
        raise ValueError('bounded paired event-tree configuration required')
    edges,bins=B.discretize(x);events=[]
    for h in (1,2):
        pred=np.zeros(len(rows));trees=[];losses=[float(np.average(target[:,h]**2,weights=w))]
        for _ in range(rounds):
            residual=target[:,h]-pred;p,c=pseudo(residual,w,groups,rows)
            tree=B.tree_fit(bins,edges,p,c,max_depth,min_leaf,leaf_l2)
            direction=anchor(B.tree_predict(tree,x),groups,rows)
            numerator=float((w*residual)@direction);denominator=float(w@(direction**2))
            if numerator<=1e-12 or denominator<=1e-12:break
            scale=learning_rate*min(1.,numerator/denominator);proposal=pred+scale*direction
            loss=float(np.average((target[:,h]-proposal)**2,weights=w))
            if not math.isfinite(loss):raise ValueError('nonfinite paired event loss')
            if loss>=losses[-1]-1e-12:break
            trees.append({'scale':scale,'tree':tree});pred=proposal;losses.append(loss)
        events.append({'trees':trees,'training_loss':losses})
    return {'kind':KIND,'label_semantics':R.LABEL,'feature_version':R.FEATURE_VERSION,'feature_names':R.FEATURE_NAMES,
        'public_feature_names':R.PUBLIC_NAMES,'heads':M.HEADS,'cash':R.fit(rows,l2=100.),'events':events,
        'max_depth':max_depth,'rounds':rounds,'learning_rate':learning_rate,'min_leaf':min_leaf,'leaf_l2':leaf_l2,
        'event_scores_are_calibrated_probabilities':False,'production_enabled':False,'real_room_profit_proven':False}


def check_tree(tree,depth):
    finite=lambda v:type(v) in (int,float) and math.isfinite(v)
    if not isinstance(tree,dict):raise ValueError('tree node required')
    if set(tree)=={'value'}:
        if not finite(tree['value']):raise ValueError('finite event leaf required')
        return
    if (depth<=0 or set(tree)!={'feature','threshold','left','right'} or type(tree['feature']) is not int
        or tree['feature'] not in range(len(R.FEATURE_NAMES)) or not finite(tree['threshold']) or not -2<=tree['threshold']<=2):
        raise ValueError('bounded comparison-feature split required')
    check_tree(tree['left'],depth-1);check_tree(tree['right'],depth-1)


def raw(model,x):
    if (model.get('kind')!=KIND or model.get('label_semantics')!=R.LABEL or model.get('feature_version')!=R.FEATURE_VERSION
        or model.get('feature_names')!=R.FEATURE_NAMES or model.get('public_feature_names')!=R.PUBLIC_NAMES
        or model.get('heads')!=M.HEADS or model.get('event_scores_are_calibrated_probabilities') is not False
        or type(model.get('max_depth')) is not int or model['max_depth'] not in (1,2,3)
        or not isinstance(model.get('events'),list) or len(model['events'])!=2):raise ValueError('compatible paired event model required')
    cash=model['cash']
    if (cash.get('kind')!=R.KIND or cash.get('label_semantics')!=R.LABEL or cash.get('feature_version')!=R.FEATURE_VERSION
        or cash.get('feature_names')!=R.FEATURE_NAMES or cash.get('public_feature_names')!=R.PUBLIC_NAMES
        or cash.get('replacement_threshold')!=0.):raise ValueError('compatible native cash head required')
    weights=np.asarray(cash.get('weights'),dtype=float)
    if weights.shape!=(len(R.FEATURE_NAMES),) or not np.isfinite(weights).all():raise ValueError('finite cash weights required')
    out=np.zeros((len(x),3));out[:,0]=x@weights
    for j,head in enumerate(model['events'],1):
        if not isinstance(head,dict) or not isinstance(head.get('trees'),list) or len(head['trees'])>100:raise ValueError('bounded event ensemble required')
        for entry in head['trees']:
            if (not isinstance(entry,dict) or set(entry)!={'scale','tree'} or type(entry['scale']) not in (int,float)
                or not math.isfinite(entry['scale']) or not 0<entry['scale']<=1):raise ValueError('finite bounded tree scale required')
            check_tree(entry['tree'],model['max_depth']);out[:,j]+=entry['scale']*B.tree_predict(entry['tree'],x)
    if not np.isfinite(out).all():raise ValueError('nonfinite event-tree output')
    return out


def predict_pool(model,vectors,*,baseline_index):
    x=R.public_vectors(vectors,baseline_index);out=raw(model,x);out-=out[baseline_index].copy()
    return out.T.tolist()


def evaluate(rows,model,policy):
    x,_,w,groups,_=R.paired_arrays(rows);target=M.targets(rows,groups);pred=anchor(raw(model,x),groups,rows);by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline']);heads=pred[idx].T;kw=dict(baseline_index=idx.index(base),kind=rows[base]['kind'],allowed_kinds=F.SCOPES[policy['scope']])
        if policy['mode']=='guard':chosen=F.select_index(heads,**kw,event_margin=policy['event_margin'],min_cash=0.)
        elif policy['mode']=='utility':chosen=S.select_index(heads,**kw,hu_value=policy['hu_value'],fire_value=policy['fire_value'])
        else:raise ValueError('registered event policy mode required')
        i=idx[chosen];by_hand[hand].append([rows[i]['y']-rows[base]['y'],int(i!=base),max(rows[k]['y'] for k in idx)-rows[i]['y'],
            rows[i]['hu_after_root']-rows[base]['hu_after_root'],rows[i]['dealin_after_root']-rows[base]['dealin_after_root']])
    metrics={key:float(np.average(value,weights=w)) for j,name in enumerate(('cash','hu','fire'))
        for key,value in [(name+'_pair_mse',(pred[:,j]-target[:,j])**2),(name+'_zero_mse',target[:,j]**2)]}
    return metrics,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}

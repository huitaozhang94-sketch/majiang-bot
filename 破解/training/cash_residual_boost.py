"""Offline paired cash correction; event heads retain the preceding model.

Cash leaves are in score units. Scores are not calibrated win probabilities.
"""
from collections import defaultdict
import math
import numpy as np
from . import joint_event_boost as B

R=B.R
KIND='paired-cash-residual-tree-with-event-guards-v1'


def fit_head(x,target,weights,groups,rows,*,max_depth=2,rounds=40,learning_rate=.1,min_leaf=64,leaf_l2=20.):
    if (max_depth not in (1,2,3) or type(rounds) is not int or not 1<=rounds<=100
        or type(min_leaf) is not int or min_leaf<2 or not 0<learning_rate<=1
        or not math.isfinite(leaf_l2) or leaf_l2<=0
        or not all(np.isfinite(v).all() for v in (x,target,weights))):
        raise ValueError('finite bounded residual tree training required')
    edges,bins=B.B.discretize(x);pred=np.zeros(len(rows));trees=[]
    losses=[float(np.average(target**2,weights=weights))]
    for _ in range(rounds):
        residual=target-pred;p,c=B.pseudo(residual,weights,groups,rows)
        tree=B.B.tree_fit(bins,edges,p,c,max_depth,min_leaf,leaf_l2)
        direction=B.anchor(B.B.tree_predict(tree,x),groups,rows)
        numerator=float((weights*residual)@direction);denominator=float(weights@(direction**2))
        if numerator<=1e-12 or denominator<=1e-12:break
        scale=learning_rate*min(1.,numerator/denominator);proposal=pred+scale*direction
        loss=float(np.average((target-proposal)**2,weights=weights))
        if not math.isfinite(loss):raise ValueError('nonfinite paired cash loss')
        if loss>=losses[-1]-1e-12:break
        trees.append({'scale':scale,'tree':tree});pred=proposal;losses.append(loss)
    return {'trees':trees,'training_loss':losses}


def tree_raw(head,x,*,max_depth):
    if not isinstance(head,dict) or not isinstance(head.get('trees'),list) or len(head['trees'])>100:
        raise ValueError('bounded cash residual ensemble required')
    result=np.zeros(len(x))
    for entry in head['trees']:
        if (not isinstance(entry,dict) or set(entry)!={'scale','tree'} or type(entry['scale']) not in (int,float)
            or not math.isfinite(entry['scale']) or not 0<entry['scale']<=1):raise ValueError('bounded residual tree scale required')
        B.check_tree(entry['tree'],max_depth);result+=entry['scale']*B.B.tree_predict(entry['tree'],x)
    if not np.isfinite(result).all():raise ValueError('nonfinite cash residual output')
    return result


def fit(rows):
    parent=B.fit(rows,max_depth=3,rounds=40,learning_rate=.1,min_leaf=64,leaf_l2=20.)
    x,_,w,g,_=R.paired_arrays(rows);target=B.M.targets(rows,g)
    initial=B.anchor(B.raw(parent,x),g,rows)[:,0]
    head=fit_head(x,target[:,0]-initial,w,g,rows)
    return {'kind':KIND,'parent':parent,'cash_residual':head,'cash_depth':2,
        'production_enabled':False,'real_room_profit_proven':False}


def raw(model,x):
    if model.get('kind')!=KIND or model.get('cash_depth')!=2:raise ValueError('registered cash residual model required')
    out=B.raw(model['parent'],x);out[:,0]+=tree_raw(model['cash_residual'],x,max_depth=2)
    return out


def predict_pool(model,vectors,*,baseline_index):
    x=R.public_vectors(vectors,baseline_index);out=raw(model,x);out-=out[baseline_index].copy()
    return out.T.tolist()


def evaluate(rows,model,*,scope,veto_roots):
    x,_,w,g,_=R.paired_arrays(rows);target=B.M.targets(rows,g);pred=B.anchor(raw(model,x),g,rows)
    by_hand=defaultdict(list)
    for key,idx in g.items():
        base=next(i for i in idx if rows[i]['baseline'])
        chosen=B.F.select_index(pred[idx].T,baseline_index=idx.index(base),kind=rows[base]['kind'],
            allowed_kinds=B.F.SCOPES[scope],event_margin=0.,min_cash=0.)
        i=idx[chosen]
        if key in veto_roots and rows[i]['action']['type'] in ('guo','pass'):i=base
        by_hand[key[0]].append([rows[i]['y']-rows[base]['y'],int(i!=base),max(rows[k]['y'] for k in idx)-rows[i]['y'],
            rows[i]['hu_after_root']-rows[base]['hu_after_root'],rows[i]['dealin_after_root']-rows[base]['dealin_after_root']])
    metrics={key:float(np.average(value,weights=w)) for j,name in enumerate(('cash','hu','fire'))
        for key,value in [(name+'_pair_mse',(pred[:,j]-target[:,j])**2),(name+'_zero_mse',target[:,j]**2)]}
    return metrics,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}

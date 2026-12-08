"""Research shallow trees for projected, within-root squared net-return loss."""
from collections import defaultdict
import math
import numpy as np
from . import full_action_model as M
from .full_action_features import FEATURE_NAMES,FEATURE_VERSION
from .terminal_targets import LABEL

KIND='public-full-action-root-projected-boost-v1'


def center(values,groups):
    out=values.copy()
    for idx in groups.values():out[idx]-=out[idx].mean()
    return out


def discretize(x):
    edges=[];bins=np.empty(x.shape,dtype=np.uint8)
    for f in range(x.shape[1]):
        unique=np.unique(x[:,f])
        cuts=(unique[:-1]+unique[1:])/2 if len(unique)<=16 else np.unique(np.quantile(x[:,f],np.linspace(0,1,17)[1:-1]))
        cuts=cuts[cuts<unique[-1]];edges.append(cuts);bins[:,f]=np.searchsorted(cuts,x[:,f],side='left')
    return edges,bins


def tree_fit(bins,edges,residual,weights,depth,min_leaf,l2):
    def grow(idx,left_depth):
        w=weights[idx];g=w*residual[idx];total_w=float(w.sum());total_g=float(g.sum())
        leaf={'value':total_g/(total_w+l2)}
        if not left_depth or len(idx)<2*min_leaf:return leaf
        parent=total_g**2/(total_w+l2);best=None;best_gain=1e-12
        for f,cuts in enumerate(edges):
            if not len(cuts):continue
            b=bins[idx,f];n=len(cuts)+1
            cw=np.cumsum(np.bincount(b,weights=w,minlength=n))[:-1]
            cg=np.cumsum(np.bincount(b,weights=g,minlength=n))[:-1]
            count=np.cumsum(np.bincount(b,minlength=n))[:-1]
            gain=cg**2/(cw+l2)+(total_g-cg)**2/(total_w-cw+l2)-parent
            gain[(count<min_leaf)|(len(idx)-count<min_leaf)]=-np.inf
            k=int(np.argmax(gain))
            if gain[k]>best_gain:best_gain=float(gain[k]);best=(f,k)
        if best is None:return leaf
        f,k=best;mask=bins[idx,f]<=k
        return {'feature':f,'threshold':float(edges[f][k]),'left':grow(idx[mask],left_depth-1),
            'right':grow(idx[~mask],left_depth-1)}
    return grow(np.arange(len(residual)),depth)


def tree_predict(tree,x):
    out=np.empty(len(x))
    def visit(node,idx):
        if 'value' in node:out[idx]=node['value'];return
        left=x[idx,node['feature']]<=node['threshold']
        visit(node['left'],idx[left]);visit(node['right'],idx[~left])
    visit(tree,np.arange(len(x)));return out


def fit(rows,*,max_depth=2,rounds=40,learning_rate=.1,min_leaf=16,leaf_l2=10.):
    x,_,_,target,w,groups=M.arrays(rows)
    if (type(max_depth) is not int or max_depth not in (1,2,3) or type(rounds) is not int or not 1<=rounds<=100
        or type(min_leaf) is not int or min_leaf<2 or type(learning_rate) not in (int,float)
        or not math.isfinite(learning_rate) or not 0<learning_rate<=1
        or type(leaf_l2) not in (int,float) or not math.isfinite(leaf_l2) or leaf_l2<=0):
        raise ValueError('bounded shallow boost configuration required')
    edges,bins=discretize(x);pred=np.zeros(len(x));trees=[]
    losses=[float(np.average(target**2,weights=w))]
    for _ in range(rounds):
        residual=target-pred;tree=tree_fit(bins,edges,residual,w,max_depth,min_leaf,leaf_l2)
        direction=center(tree_predict(tree,x),groups);numerator=float((w*residual)@direction);denominator=float(w@(direction**2))
        if numerator<=1e-12 or denominator<=1e-12:break
        scale=learning_rate*min(1.,numerator/denominator);proposal=pred+scale*direction
        loss=float(np.average((target-proposal)**2,weights=w))
        if not math.isfinite(loss):raise ValueError('nonfinite centered tree update')
        if loss>=losses[-1]-1e-12:break
        trees.append({'scale':scale,'tree':tree});pred=proposal;losses.append(loss)
    return {'kind':KIND,'feature_version':FEATURE_VERSION,'feature_names':list(FEATURE_NAMES),
        'label_semantics':LABEL,'trees':trees,'max_depth':max_depth,'rounds':rounds,'learning_rate':learning_rate,
        'min_leaf':min_leaf,'leaf_l2':leaf_l2,'training_loss':losses,'rows':len(rows),'roots':len(groups),
        'target':'root-centered complete future net; shallow public residual trees with projected descent',
        'production_enabled':False,'real_room_profit_proven':False}


def check_tree(tree,depth):
    if not isinstance(tree,dict):raise ValueError('invalid tree node')
    finite=lambda v:type(v) in (int,float) and math.isfinite(v)
    if set(tree)=={'value'}:
        if not finite(tree['value']):raise ValueError('nonfinite leaf')
        return
    if (depth<=0 or set(tree)!={'feature','threshold','left','right'} or type(tree['feature']) is not int
        or tree['feature'] not in range(len(FEATURE_NAMES)) or not finite(tree['threshold']) or not 0<=tree['threshold']<=1):
        raise ValueError('invalid bounded tree split')
    check_tree(tree['left'],depth-1);check_tree(tree['right'],depth-1)


def predict_pool(model,vectors):
    x=M.inputs(vectors)
    if (len(x)<2 or model.get('kind')!=KIND or model.get('feature_version')!=FEATURE_VERSION
        or model.get('feature_names')!=FEATURE_NAMES or model.get('label_semantics')!=LABEL
        or type(model.get('max_depth')) is not int or model['max_depth'] not in (1,2,3)
        or not isinstance(model.get('trees'),list) or len(model['trees'])>100):
        raise ValueError('compatible public projected tree model required')
    out=np.zeros(len(x))
    for t in model['trees']:
        if (not isinstance(t,dict) or set(t)!={'scale','tree'} or type(t['scale']) not in (int,float)
            or not math.isfinite(t['scale']) or not 0<t['scale']<=1):raise ValueError('invalid tree scale')
        check_tree(t['tree'],model['max_depth']);out+=t['scale']*tree_predict(t['tree'],x)
    out-=out.mean()
    if not np.isfinite(out).all():raise ValueError('nonfinite pool scores')
    return out.tolist()


def root_outcomes(rows,model):
    _,y,_,target,w,groups=M.arrays(rows);pred=np.empty(len(rows));by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        scores=predict_pool(model,[rows[i]['x'] for i in idx]);pred[idx]=scores
        base=next(i for i in idx if rows[i]['baseline'])
        chosen=base if max(scores)<=scores[idx.index(base)]+1e-10 else idx[int(np.argmax(scores))]
        by_hand[hand].append([y[chosen]-y[base],int(chosen!=base),max(y[idx])-y[chosen],
            rows[chosen]['hu_after_root']-rows[base]['hu_after_root'],rows[chosen]['dealin_after_root']-rows[base]['dealin_after_root']])
    return pred,target,w,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}


def metrics(rows,model):
    pred,target,w,by_hand=root_outcomes(rows,model);means=np.asarray(list(by_hand.values()))
    return {'hands_with_decision_roots':len(by_hand),'roots':len({(r['hand_id'],r['root_id']) for r in rows}),'rows':len(rows),
        'centered_mse':float(np.average((target-pred)**2,weights=w)),'zero_advantage_mse':float(np.average(target**2,weights=w)),
        'one_action_then_frozen_policy_root_delta':float(means[:,0].mean()),'changed_root_fraction':float(means[:,1].mean()),
        'oracle_root_regret':float(means[:,2].mean()),'root_future_hu_delta':float(means[:,3].mean()),
        'root_future_dealin_delta':float(means[:,4].mean()),'scope':'root calibration; not full-policy game profit or live probability'}

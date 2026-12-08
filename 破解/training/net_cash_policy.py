"""Net-only offline improvement; Hu/fire remain descriptive diagnostics.

Legality, manual confirmation and data provenance belong to the caller.
No extra Hu reward, fire penalty or structural veto changes the cash ranking.
"""
from collections import defaultdict
import math
import numpy as np
from . import mean_native_model as M


def goal_met(confirmed_games,net):
    if (type(confirmed_games) is not int or confirmed_games<1 or type(net) not in (int,float)
        or not math.isfinite(net)):raise ValueError('confirmed complete games and finite net required')
    normalized=net*29/confirmed_games
    if not math.isfinite(normalized):raise ValueError('finite normalized net required')
    return normalized>100


def choose(cash,*,baseline_index):
    values=np.asarray(cash,dtype=float)
    if (values.ndim!=1 or len(values)<2 or not np.isfinite(values).all() or type(baseline_index) is not int
        or baseline_index not in range(len(values)) or values[baseline_index]!=0):raise ValueError('complete finite cash pool and exact native anchor required')
    best=int(np.argmax(values))
    return best if values[best]>1e-10 else baseline_index


def training_candidate(cohort):
    value=cohort.get('root_net_delta')
    return type(value) in (int,float) and math.isfinite(value) and value>0


def evaluate(rows,model):
    x,target,w,groups=M.arrays(rows);pred=x@M.matrix(model).T;by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline']);chosen=idx[choose(pred[idx,0],baseline_index=idx.index(base))]
        by_hand[hand].append([target[chosen,0],int(chosen!=base),max(target[idx,0])-target[chosen,0],target[chosen,1],target[chosen,2]])
    metrics={key:float(np.average(value,weights=w)) for j,name in enumerate(('cash','hu','fire'))
        for key,value in [(name+'_pair_mse',(pred[:,j]-target[:,j])**2),(name+'_zero_mse',target[:,j]**2)]}
    return metrics,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}

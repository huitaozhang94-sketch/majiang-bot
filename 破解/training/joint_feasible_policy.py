"""Research feasibility on signed predictions, never a safety guarantee."""
from collections import defaultdict
import math
import numpy as np
from . import joint_multiobjective as M
from .joint_scoped_policy import SCOPES


def select_index(heads,*,baseline_index,kind,allowed_kinds,event_margin,min_cash):
    h=np.asarray(heads,dtype=float)
    if h.ndim!=2 or h.shape[0]!=3 or h.shape[1]<2 or not np.isfinite(h).all():raise ValueError('finite complete three-head pool required')
    if type(baseline_index) is not int or baseline_index not in range(h.shape[1]) or np.any(h[:,baseline_index]!=0):
        raise ValueError('exact native-zero anchor required')
    if (not isinstance(allowed_kinds,(tuple,list)) or len(set(allowed_kinds))!=len(allowed_kinds)
        or not set(allowed_kinds)<=set(SCOPES['nonwin'])):raise ValueError('explicit nonwin-only scope required')
    if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (event_margin,min_cash)):
        raise ValueError('nonnegative finite prediction margins required')
    if kind not in (*SCOPES['nonwin'],'ron_offer'):raise ValueError('known public action scope required')
    if kind not in allowed_kinds:return baseline_index
    feasible=[i for i in range(h.shape[1]) if i!=baseline_index and h[0,i]>max(1e-10,min_cash)
        and h[1,i]>=event_margin and h[2,i]<=-event_margin]
    return max(feasible,key=lambda i:h[0,i]) if feasible else baseline_index


def evaluate(rows,model,*,allowed_kinds,event_margin,min_cash):
    metrics,_=M.evaluate(rows,model,hu_value=0.,fire_value=0.)
    x,_,_,groups,_=M.R.paired_arrays(rows);pred=x@M.weights(model).T;by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline'])
        chosen=idx[select_index(pred[idx].T,baseline_index=idx.index(base),kind=rows[base]['kind'],allowed_kinds=allowed_kinds,
            event_margin=event_margin,min_cash=min_cash)]
        by_hand[hand].append([rows[chosen]['y']-rows[base]['y'],int(chosen!=base),
            max(rows[i]['y'] for i in idx)-rows[chosen]['y'],rows[chosen]['hu_after_root']-rows[base]['hu_after_root'],
            rows[chosen]['dealin_after_root']-rows[base]['dealin_after_root']])
    return metrics,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}

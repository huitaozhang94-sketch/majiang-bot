"""Offline partial-policy evaluation; Hu/Guo always retains the native anchor."""
from collections import defaultdict
import numpy as np
from . import joint_multiobjective as M

SCOPES={'nonwin':('discard_ev','own_kong','meld_response'),'responses':('own_kong','meld_response')}


def select_index(heads,*,baseline_index,kind,allowed_kinds,hu_value,fire_value):
    if (not isinstance(allowed_kinds,(tuple,list)) or len(set(allowed_kinds))!=len(allowed_kinds)
        or not set(allowed_kinds)<=set(SCOPES['nonwin'])):raise ValueError('explicit nonwin-only policy scope required')
    scores=M.utility(heads,hu_value=hu_value,fire_value=fire_value)
    if type(baseline_index) is not int or baseline_index not in range(len(scores)):raise ValueError('known native baseline required')
    if kind not in (*SCOPES['nonwin'],'ron_offer'):raise ValueError('known action kind required')
    if kind not in allowed_kinds or max(scores)<=1e-10:return baseline_index
    return int(np.argmax(scores))


def evaluate(rows,model,*,hu_value,fire_value,allowed_kinds):
    metrics,_=M.evaluate(rows,model,hu_value=hu_value,fire_value=fire_value)
    x,_,_,groups,_=M.R.paired_arrays(rows);pred=x@M.weights(model).T;by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline'])
        local=select_index(pred[idx].T,baseline_index=idx.index(base),kind=rows[base]['kind'],allowed_kinds=allowed_kinds,
            hu_value=hu_value,fire_value=fire_value);chosen=idx[local]
        by_hand[hand].append([rows[chosen]['y']-rows[base]['y'],int(chosen!=base),
            max(rows[i]['y'] for i in idx)-rows[chosen]['y'],rows[chosen]['hu_after_root']-rows[base]['hu_after_root'],
            rows[chosen]['dealin_after_root']-rows[base]['dealin_after_root']])
    return metrics,{h:np.mean(values,axis=0).tolist() for h,values in by_hand.items()}

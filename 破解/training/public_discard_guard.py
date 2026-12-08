"""Public-only baseline-relative constraints for automatic Q candidates.

Consume the SAME V.discard_options call used for this decision. No state,
private hands, future labels, scores or model outputs are accepted. Outer
manual/big-hand route priority remains the caller's responsibility.
"""
import copy
import math
from numbers import Real

VERSION='public-discard-baseline-progress-live-ready-guard-v1'


def _action(action):
    if (not isinstance(action,dict) or set(action)!={'type','tile'} or action['type']!='discard'
            or type(action['tile']) is not int or not 0<=action['tile']<27):
        raise ValueError('explicit legal discard action required')
    return action['tile']


def guard_candidates(baseline,candidates,legal_actions,public_options):
    """Return allowed actions and an audit; baseline is first and preserved.

    Increasing structural shanten is prohibited. When baseline is live ready,
    candidate must remain ready with positive public-unseen waits. Same-progress
    live swaps can reduce outs or pursue value/safety; this is not an outs cap.
    """
    base_tile=_action(baseline)
    if baseline not in legal_actions:raise ValueError('baseline is outside legal menu')
    if not isinstance(candidates,list) or not candidates:raise ValueError('declared candidates required')
    if not isinstance(public_options,list) or not public_options:raise ValueError('same-call public options required')
    options={}
    for raw in public_options:
        if not isinstance(raw,dict) or type(raw.get('tile')) is not int or not 0<=raw['tile']<27:raise ValueError('invalid public option tile')
        if raw['tile'] in options:raise ValueError('duplicate public option')
        xt=raw.get('shanten');outs=raw.get('ukeire')
        if (not isinstance(xt,Real) or isinstance(xt,bool) or not math.isfinite(xt) or xt<0
                or not isinstance(outs,Real) or isinstance(outs,bool) or not math.isfinite(outs) or outs<0):raise ValueError('invalid public structural option')
        options[raw['tile']]={'shanten':xt,'ukeire':outs}
    if base_tile not in options:raise ValueError('baseline public option missing')
    base=options[base_tile];live=base['shanten']==0 and base['ukeire']>0
    allowed=[copy.deepcopy(baseline)];blocked=[];seen={base_tile}
    for candidate in candidates:
        tile=_action(candidate)
        if candidate not in legal_actions or tile not in options:raise ValueError('candidate is illegal or has no same-call public option')
        if tile in seen:continue
        seen.add(tile);option=options[tile];reasons=[]
        if option['shanten']>base['shanten']:reasons.append('increases_baseline_shanten')
        if live and not (option['shanten']==0 and option['ukeire']>0):reasons.append('breaks_baseline_live_ready')
        if reasons:blocked.append({'tile':tile,'reasons':reasons})
        else:allowed.append(copy.deepcopy(candidate))
    return allowed,{'version':VERSION,'baseline_tile':base_tile,'baseline_shanten':base['shanten'],
                    'baseline_live_ready':live,'blocked':blocked,'allowed_tiles':[a['tile'] for a in allowed],
                    'outs_non_decrease_required':False,'scope':'automatic Q only; outer manual route priority required'}

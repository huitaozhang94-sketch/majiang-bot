"""Public structural prior for experimental overrides, not a new value policy.

This only decides whether to retain a native Peng instead of a learned Guo.
It does not force Peng, replace human plans, or prove financial improvement.
"""
from collections import Counter
from . import action_successors as A
from .joint_selector import canonical


def veto(observation,baseline,candidate):
    if baseline==candidate:return {'veto':False,'reason':'native_unchanged'}
    if baseline.get('type')!='peng' or candidate.get('type') not in ('guo','pass'):
        return {'veto':False,'reason':'outside_peng_to_pass_override'}
    try:
        state,evidence=A.public_state(observation);_,code=A.helpers()
        import decision_value as V
        import room_rules as RR
        hand=[code(t) for t in state['hand']];pairs=sum(n//2 for n in Counter(hand).values())
        native_projection=A.project(observation,canonical(baseline));proposed_projection=A.project(observation,canonical(candidate))
        if not state.get('melds') and len(hand)==13 and pairs>=5:
            return {'veto':False,'reason':'near_seven_pairs_requires_value_comparison'}
        def views(projection):
            result=[]
            for branch in projection['branches']:
                s=RR.bind({'room':observation.get('room'),'state':branch['state']})['state']
                h=[code(t) for t in s['hand']];value=V.summary(h,len(s.get('melds') or []),s,evidence['counts'])
                result.append((value['shanten'],V.legal_suits(h,s)))
            return result
        native=views(native_projection);proposed=views(proposed_projection)
        details={'native_shanten_range':[min(v[0] for v in native),max(v[0] for v in native)],
            'proposed_shanten_range':[min(v[0] for v in proposed),max(v[0] for v in proposed)]}
        if (not V.legal_suits(hand,state) and all(v[1] for v in native) and not any(v[1] for v in proposed)):
            return dict(details,veto=True,reason='native_peng_clears_last_lack')
        if min(v[0] for v in proposed)>max(v[0] for v in native):
            return dict(details,veto=True,reason='all_native_followups_have_better_public_shanten')
        return dict(details,veto=False,reason='no_certain_public_progress_loss')
    except (ValueError,TypeError,KeyError,ArithmeticError):return {'veto':True,'reason':'unsupported_projection_retain_native'}

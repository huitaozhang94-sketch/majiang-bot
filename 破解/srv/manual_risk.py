"""Bounded risk override for an explicit target; scores are not probabilities."""
import math
from tile_state import visible_counts

def guard(hand,state,chosen,scores,C,forced=False):
    import defense as D
    import infer as I
    import strategy_value as S
    codes=sorted(set(hand).intersection(scores))
    if forced:codes=[c for c in codes if c//9==state.get('dingque_suit')]
    meta={'changed':False,'basis':'公开线索的相对损失压力，非点炮概率或净收益',
          'forced_lack':forced}
    if chosen not in codes or len(codes)<2:return chosen,meta
    seat=state.get('my_index',0)
    profiles=I.infer_all(state,seat)
    pressure,_=S.loss_pressure(state,seat,codes,profiles)
    if any(not math.isfinite(pressure.get(c,float('nan'))) for c in codes):return chosen,meta
    threat=max(D.threat_level(state,seat),min(1.,1.15*max([p.get('tenpai_prob',0) for p in profiles.values()] or [0.])))
    meta.update(threat=threat,chosen_pressure=pressure[chosen],
                candidates={C.label_of(c):pressure[c] for c in codes})
    if threat<.6 and pressure[chosen]<.6:return chosen,meta
    mk=len(state.get('melds') or []);vis=visible_counts(state)
    live=[]
    for c in codes:
        rest=list(hand);rest.remove(c)
        if C.E.xiangting(rest,mk)==0 and C.V.live_waits(rest,mk,state,visible=vis):live.append(c)
    pool=live if live else codes
    # Under pressure permit at most one unit of target delay. A legal live
    # ready destination stays preferred to retreating into an unready hand.
    eligible=[c for c in pool if scores[c][0]<=scores[chosen][0]+1]
    if not eligible:return chosen,meta
    safer=min(eligible,key=lambda c:(pressure[c],scores[c],c))
    if pressure[chosen]-pressure[safer]>=.15 and pressure[safer]<=pressure[chosen]*.7:
        meta.update(changed=safer!=chosen,original_tile=C.label_of(chosen),
                    selected_tile=C.label_of(safer),selected_pressure=pressure[safer],
                    note='对手威胁较高，暂缓追大，优先降低相对损失压力并保留可用活听')
        return safer,meta
    meta['note']='当前威胁较高，目标允许范围内没有明显更低压力的替代牌'
    return chosen,meta

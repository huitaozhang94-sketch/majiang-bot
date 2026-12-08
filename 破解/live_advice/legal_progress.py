"""Exact public completion distance after a forced missing-suit discard."""
from functools import lru_cache

from srv.tile_state import tile_code


def _record(table, key, cost, mask):
    old = table.get(key)
    if old is None or cost < old[0]:
        table[key] = cost, mask
    elif cost == old[0]:
        table[key] = cost, mask | old[1]


@lru_cache(maxsize=4096)
def _suited(held, maximum, slots):
    # Covers every standard suited decomposition. At a rank, the only
    # obligations from earlier choices are sequences started 1 and 2 ranks ago.
    states = {(0,0,0,0):(0,0)}
    for rank, (own,cap) in enumerate(zip(held,maximum)):
        nxt = {}
        for (older,last,groups,eye),(cost,mask) in states.items():
            due = older+last
            for new in range(1 + (min(slots-groups,cap-due) if rank < 7 else 0)):
                for triplet in range(1 + int(groups+new < slots and due+new+3 <= cap)):
                    used = due+new+3*triplet
                    if used > cap:
                        continue
                    for pair in range(1 + int(eye==0 and used+2<=cap)):
                        missing = max(0,used+2*pair-own)
                        _record(nxt,(last,new,groups+new+triplet,eye+pair),
                                cost+missing,mask | ((1<<rank) if missing else 0))
        states=nxt
    return {(g,p):value for (older,last,g,p),value in states.items() if not older and not last}


def completion(held, unseen, lack, melds):
    """Minimum acquisitions to Hu; improving codes are the union over tied targets."""
    suits=[s for s in range(3) if s!=lack]
    slots=4-melds
    maximum=tuple(a+b for a,b in zip(held,unseen))
    tables=[]
    for suit in suits:
        lo=9*suit
        tables.append(_suited(held[lo:lo+9],maximum[lo:lo+9],slots))
    best={}
    for (groups,eye),(cost,mask) in tables[0].items():
        other=tables[1].get((slots-groups,1-eye))
        if other is not None:
            _record(best,'hu',cost+other[0],(mask<<(9*suits[0])) | (other[1]<<(9*suits[1])))
    if not melds:
        pairs={0:(0,0)}
        for code in range(27):
            if code//9==lack:
                continue
            nxt={}
            for have,(cost,mask) in pairs.items():
                for n in range(1+min(maximum[code]//2,7-have)):
                    missing=max(0,2*n-held[code])
                    _record(nxt,have+n,cost+missing,mask | ((1<<code) if missing else 0))
            pairs=nxt
        if 7 in pairs:
            _record(best,'hu',*pairs[7])
    if 'hu' not in best:
        return None
    cost,mask=best['hu']
    return cost, {code:unseen[code] for code in range(27) if mask & (1<<code)}


def annotate(body,response,C):
    state=body.get('state') or {}
    lack=state.get('dingque_suit')
    if (body.get('ruleset')!='sichuan' or body.get('available')!=['discard']
            or response.get('action_type')!='discard' or type(lack) is not int or lack not in range(3)
            or state.get('is_my_turn') is not True or state.get('game_over')
            or state.get('my_index') in (state.get('won_players') or [])):
        return response
    try:
        return _after_discard(state,lack,response,C)
    except (KeyError,TypeError,ValueError,IndexError):
        return response


def _after_discard(state,lack,response,C):
    from public_feasibility import inventory_evidence
    label=response['tile_label']
    code=C.MS._label_code(label)
    hand=[tile_code(t) for t in state['hand']]
    melds=state['melds']
    if (code not in hand or None in hand or code//9!=lack or not isinstance(melds,list)
            or len(hand)+3*len(melds)!=14 or not 0<=len(melds)<=4):
        return response
    hand.remove(code)
    forced=sum(c//9==lack for c in hand)
    if not forced:
        return response
    inventory=inventory_evidence(state)
    if not inventory['verified'] or any(tile_code(t)//9==lack for g in melds for t in g['tiles']):
        return response
    held=tuple(hand.count(c) for c in range(27))
    unseen=tuple(4-inventory['counts'].get(c,0) for c in range(27))
    reachable=completion(held,unseen,lack,len(melds))
    old=response.get('analysis') or {}
    if reachable is None:
        return dict(response,analysis=dict(old,legal_progress=dict(status='no_public_target',lack_tiles=forced),
            explanation=('按已见牌核算，剩余库存已无法补成合法胡牌。\n'+str(old.get('explanation') or ''))[:480]))
    need,outs=reachable
    progress=dict(status='verified',lack_tiles=forced,minimum_acquisitions=need,legal_shanten=need-1,
                  structural_shanten=old.get('shanten'),improving_unseen=sum(outs.values()),
                  improving_tiles={C.label_of(c):n for c,n in outs.items()})
    text=(f'打{C.A.human(label)}后还剩{forced}张定缺牌。最少还需进{need}张可用牌才能胡'
          f'（{need-1}向听），有{len(outs)}种、共{sum(outs.values())}张公开未见的改善牌。')
    analysis=dict(old,legal_progress=progress,shanten=need-1)
    chances=old.get('chance_analysis') or {}
    if chances.get('selected'):
        # Discarding any tile of the forced suit retains the same legal material.
        # The old equal-stock chance described three-suit structural improvement.
        chances=dict(chances)
        for key in ('selected','alternative'):
            row=chances.get(key)
            if row:
                chances[key]=dict(row,shanten=need-1,live_outs=sum(outs.values()),self_draw_chance=None,
                    improvement_chance=None,outs_kind='缩短合法成牌距离的公开未见张',
                    assumption='按手牌、已见库存、定缺和副露计算；改善张也可能被对手占用。')
        chances['basis']='公开库存内能缩短合法成牌距离的张数'
        analysis['chance_analysis']=chances
    # Preserve non-speed reasons (e.g. risk of the forced options) shown by the
    # upstream decider, replacing the old structural progress and chance lines.
    prior=str(old.get('explanation') or '').splitlines()
    prior=[line for line in prior if not line.startswith(('打法：','机会：','机会对比：'))]
    analysis['explanation']='\n'.join([text,*prior])[:480]
    if label in (old.get('tile_analysis') or {}):
        chosen=dict(old['tile_analysis'][label],discard_shanten=need-1,ukeire=sum(outs.values()))
        analysis['tile_analysis']=dict(old['tile_analysis'],**{label:chosen})
    return dict(response,analysis=analysis)

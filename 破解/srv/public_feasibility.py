"""Hard local ron exclusions from physical public inventory in Sichuan.

These are necessary local completion structures, not a hidden-hand predictor.
Only a consistent unclaimed-river snapshot and a tile actually in our hand can
certify inventory exclusions. Missing history or contradictory counts fall back
to unknown; no sampling, future wall, or opponent concealed cards are consumed.
"""
from collections import Counter
from tile_state import tile_code


def _group_codes(meld):
    if not isinstance(meld, dict):
        return None
    codes=[tile_code(t) for t in meld.get('tiles') or []]
    kind=str(meld.get('type') or '').lower()
    if None in codes or len(set(codes))!=1:
        return None
    if len(codes)==3 and kind in ('peng','pong','碰'):
        return codes
    if len(codes)==4 and kind in ('gang','kong','angang','minggang','bugang',
                                'an_gang','ming_gang','bu_gang','杠'):
        return codes
    return None


def inventory_evidence(state, my_index=None):
    me=state.get('my_index') if my_index is None else my_index
    hand=[tile_code(t) for t in state.get('hand') or []]
    river=state.get('river')
    valid=(type(me) is int and me in range(4) and isinstance(river,list)
           and isinstance(state.get('hand'),list) and None not in hand)
    counts=Counter(hand)
    if isinstance(river,list):
        codes=[tile_code(t) for t in river]
        valid=valid and None not in codes
        counts.update(c for c in codes if c is not None)
    groups={me:state.get('melds') or []}
    others=state.get('opponent_melds') or {}
    if not isinstance(others,dict):
        valid=False
    else:
        for seat,melds in others.items():
            try: seat=int(seat)
            except (ValueError,TypeError):
                valid=False;continue
            if seat!=me:
                if seat not in range(4): valid=False
                groups[seat]=melds
    complete={}
    for seat,melds in groups.items():
        if not isinstance(melds,list) or len(melds)>4:
            valid=False;continue
        parsed=[_group_codes(meld) for meld in melds]
        complete[seat]=len(parsed)==4 and all(c is not None for c in parsed)
        if any(c is None for c in parsed): valid=False
        for codes in parsed:
            if codes is not None: counts.update(codes)
    valid=valid and all(n<=4 for n in counts.values())
    return {'counts':dict(counts),'own_hand':set(hand),'verified':bool(valid),
            'four_melds':complete,'basis':'本家手牌、未被取走的当前牌河与完整公开碰杠；历史弃牌不重复叠加'}


def ron_structure(state, seat, code, my_index=None, evidence=None):
    """Prove local impossibility, or retain possible/unknown without claiming hu."""
    dq=(state.get('dingque_suits') or {}).get(str(seat),
        (state.get('dingque_suits') or {}).get(seat))
    if type(dq) is int and dq==code//9:
        return {'can_ron':False,'certain':True,'reason':'该门为对手定缺，不能作为胡牌门'}
    evidence=inventory_evidence(state,my_index) if evidence is None else evidence
    if not evidence['verified'] or code not in evidence['own_hand']:
        return {'can_ron':None,'certain':False,'reason':'公开库存或本次出牌来源未充分确认'}
    counts=evidence['counts'];unseen=max(0,4-counts.get(code,0))
    pair_possible=unseen>=1
    triplet_possible=unseen>=2
    sequences=[]
    if not evidence['four_melds'].get(seat,False):
        suit,rank=code//9,code%9+1
        for start in range(max(1,rank-2),min(7,rank)+1):
            companions=[suit*9+r-1 for r in range(start,start+3) if r!=rank]
            if all(counts.get(c,0)<4 for c in companions):
                sequences.append(companions)
    possible=pair_possible or triplet_possible or bool(sequences)
    return {'can_ron':None if possible else False,'certain':not possible,
            'pair_possible':pair_possible,'triplet_possible':triplet_possible,
            'sequence_companions':sequences,'candidate_unseen':unseen,
            'reason':('公开库存允许搭子或同张，仍不能确定暗手' if possible else
                      '同张配牌已耗尽，且所有顺子搭子不可行；按该一致快照无法胡本次弃牌')}

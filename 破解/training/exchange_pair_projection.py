"""Frozen exchange inference. Re-exported by diagnostics/20261119-exchange-return/package_display_model.py."""
from collections import Counter
from functools import lru_cache
from itertools import combinations
from math import comb

import numpy as np


def counts(cards):
    return np.bincount(cards,minlength=27)


def route_receipts(rank_counts, hand):
    # Pool suits before deployment to avoid spuriously favoring a suit on the
    # limited donor sample. Own blockers downweight triples without replacement.
    own=counts(hand)
    triples=[]
    weights=[]
    for ranks, number in rank_counts:
        for suit in range(3):
            triple=[9*suit+r for r in ranks]
            weight=float(number)
            for c,n in Counter(triple).items():
                weight*=comb(4-int(own[c]),n)/comb(4,n)
            if weight:
                triples.append(counts(triple))
                weights.append(weight)
    weights=np.array(weights)
    return np.stack(triples),weights/weights.sum()


def _block_counts(hist):
    return int((hist//2).sum()),int((hist>=3).sum())


def gift(tiles):
    # A receiver gets these together. Penalize a full meld or an intact pair.
    x,y,z=tiles
    return 2 if x==z or x+1==y and y+1==z else int(x==y or y==z)


def opportunity(held, triple, receipts, weights):
    cap=4-counts(triple)
    full=receipts+held
    best=np.full(len(full),-np.inf)
    routes=np.zeros(len(full),dtype=int)
    for lack in range(3):
        keep=np.arange(27)//9!=lack
        n,maximum=full[:,keep],cap[keep]
        pair_slots=np.concatenate((np.minimum(2,n)*(maximum>=2),
                                   np.maximum(0,n-2)*(maximum>=4)),axis=1)
        seven=14-np.partition(pair_slots,-7,axis=1)[:,-7:].sum(1)
        # Four different triplet codes and a distinct eye. An offered double
        # leaves at most two other copies, permitting an eye but no triplet.
        groups=np.minimum(3,n)*(maximum>=3)
        order=np.argsort(-groups,axis=1,kind='stable')[:,:5]
        ordered=np.take_along_axis(groups,order,axis=1)
        first4=ordered[:,:4].sum(1)
        lost=np.zeros_like(groups)
        np.put_along_axis(lost,order[:,:4],ordered[:,:4]-ordered[:,4:5],axis=1)
        trip=14-(first4+np.max(np.minimum(2,n)*(maximum>=2)-lost,axis=1))
        # Distance to all fourteen in one suit is a lower bound. Require
        # enough material before allowing that coarse signal to dominate.
        largest=n.reshape(-1,2,9).sum(2).max(1)
        flush=14-largest
        shape=np.column_stack((3*np.exp(-.52*seven),2*np.exp(-.47*trip),
                               4*np.exp(-.57*flush)*(largest>=8)))
        choice=shape.argmax(1)
        lack_count=full[:,~keep].sum(1)
        # A candidate that retains pairs only in the likely missing suit
        # receives no credit for those pairs. Price the time needed to clear.
        score=shape.max(1)-.09*lack_count
        better=score>best
        best[better]=score[better]
        routes[better]=choice[better]
    return float(weights@best),[float(weights@(routes==r)) for r in range(3)]


@lru_cache(maxsize=100000)
def cost(hand):
    from training.fast_shanten import xiangting
    return min(max(14-len(kept),xiangting(kept)+1,
                   0) for suit in range(3) for kept in [[c for c in hand if c//9!=suit]])


def choose(hand,base,bank):
    hand=tuple(sorted(hand))
    h=counts(hand)
    kept=h-counts(base)
    original,baseline=_block_counts(h),_block_counts(kept)
    detail=dict(native=list(base),choice=list(base),blocks_before=original,native_blocks=baseline,
                protected_blocks=baseline,changed=False)
    if original==baseline:
        return base,detail
    contenders=[]
    for suit in range(3):
        options=[]
        for triple in sorted(set(combinations([c for c in hand if c//9==suit],3))):
            left=h-counts(triple)
            blocks=_block_counts(left)
            if blocks==baseline or any(a<b for a,b in zip(blocks,baseline)):
                continue
            shape=tuple(np.repeat(np.arange(27),left).tolist())
            options.append(((cost(shape),gift(triple),-max(left.reshape(3,9).sum(1)),triple),triple))
        contenders.extend(t for _,t in sorted(options)[:3])
    if not contenders:
        return base,detail
    receipts,weights=route_receipts(bank,hand)
    # Deterministic stratification by suit and rank, common to every move.
    order=sorted(range(len(receipts)),key=lambda i:tuple(np.repeat(np.arange(27),receipts[i])))
    cdf=np.cumsum(weights[order])
    probes=[receipts[order[min(np.searchsorted(cdf,(k+.5)/24),len(order)-1)]] for k in range(24)]
    def distance(rem):
        return sum(cost(tuple(np.repeat(np.arange(27),rem+got).tolist())) for got in probes)/len(probes)
    old,routes=opportunity(kept,base,receipts,weights)
    old_cost=distance(kept)
    picks=[]
    for t in contenders:
        rem=h-counts(t)
        value,mix=opportunity(rem,t,receipts,weights)
        speed=distance(rem)-old_cost
        gap=value-old-.05*speed-.035*(gift(t)-gift(base))
        if speed<=.5:
            picks.append((gap,t,mix,speed))
    detail['candidate_count']=len(contenders)
    if not picks:
        return base,detail
    gap,t,mix,speed=max(picks,key=lambda v:(v[0],v[1]))
    detail.update(candidate=list(t),gain=gap,route_mix_before=routes,route_mix_candidate=mix,
                  expected_distance_change=speed,receipt_cases=len(receipts))
    if gap<=.005:
        return base,detail
    detail.update(choice=list(t),protected_blocks=_block_counts(h-counts(t)),changed=True)
    return t,detail

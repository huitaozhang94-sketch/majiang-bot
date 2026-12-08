"""Public unknown-tile opening search. No access to simulator wall/hands."""
import hashlib
import random
from collections import Counter
from engine.mj_engine import xiangting,best_discards,ukeire
from functools import lru_cache

def _scenarios(hand,samples,draw_count):
    if len(hand) not in (13,14) or type(samples) is not int or not 1<=samples<=256:
        raise ValueError('invalid opening search input')
    counts=Counter(hand)
    if any(type(c) is not int or not 0<=c<27 or n>4 for c,n in counts.items()):
        raise ValueError('invalid opening hand')
    unknown=[c for c in range(27) for _ in range(4-counts[c])]
    rng=random.Random(int.from_bytes(hashlib.sha256(bytes(sorted(hand))).digest()[:8],'big'))
    rows=[]
    for _ in range(samples):
        shuffled=unknown[:];rng.shuffle(shuffled);rows.append(shuffled[:draw_count])
    return rows

@lru_cache(maxsize=60000)
def _rollout_discard(cards,suit,seen):
    lack=[c for c in cards if c//9==suit]
    if lack:return lack[0]
    rows=[]
    for c in sorted(set(cards)):
        rest=list(cards);rest.remove(c);rows.append((xiangting(rest,0),c,rest))
    best=min(x[0] for x in rows);visible=dict(enumerate(seen))
    for c in range(suit*9,suit*9+9):visible[c]=4
    for c in range(27,34):visible[c]=4
    return min(((-ukeire(rest,0,visible),c) for xt,c,rest in rows if xt==best))[1]

def rollout(hand,suit,sequence):
    if len(hand) not in (13,14) or suit not in (0,1,2):raise ValueError('invalid rollout')
    cards=sorted(hand);seen=Counter(hand);discards=[];ready=None;cleared=None;won=False;used=0
    def clean():return not any(c//9==suit for c in cards)
    if clean():
        cleared=0
        if xiangting(cards,0)<=0:ready=0
    def settle(turn):
        nonlocal ready,cleared,won
        if clean() and xiangting(cards,0)<0:
            won=True
            if ready is None:ready=turn
            return
        c=_rollout_discard(tuple(cards),suit,tuple(seen.get(t,0) for t in range(27)))
        cards.remove(c);discards.append(c)
        if clean():
            if cleared is None:cleared=turn
            if ready is None and xiangting(cards,0)==0:ready=turn
    if len(cards)==14:settle(0)
    for turn,c in enumerate(sequence,1):
        if won:break
        if type(c) is not int or not 0<=c<27 or seen[c]>=4:raise ValueError('nonphysical hypothetical draw')
        cards.append(c);cards.sort();seen[c]+=1;used=turn;settle(turn)
    end=xiangting(cards,0) if clean() else 8+sum(c//9==suit for c in cards)
    return {'won':won,'ready_turn':ready,'clearing_turn':cleared,'end_shanten':end,
        'draws_used':used,'discards':discards}

def choose_lack_rollout(hand,state,samples=32,draws=8):
    if type(draws) is not int or not 1<=draws<=12:raise ValueError('invalid rollout horizon')
    scenarios=_scenarios(hand,samples,draws);candidates=[]
    for suit in range(3):
        rows=[rollout(hand,suit,sequence) for sequence in scenarios]
        candidates.append({'suit':suit,'own_draw_win_fraction':sum(r['won'] for r in rows)/samples,
            'ready_fraction':sum(r['ready_turn'] is not None for r in rows)/samples,
            'mean_ready_turn':sum(r['ready_turn'] if r['ready_turn'] is not None else draws+1 for r in rows)/samples,
            'mean_end_shanten':sum(r['end_shanten'] for r in rows)/samples})
    best=min(candidates,key=lambda r:(-r['own_draw_win_fraction'],-r['ready_fraction'],r['mean_ready_turn'],r['mean_end_shanten'],r['suit']))
    return {'suit':best['suit'],'samples':samples,'draws':draws,'candidates':candidates,
        'method':'public_own_draw_rollout_v1','basis':'hypothetical own draws only; excludes calls, opponents and real hu probability'}

def choose_lack(hand,state,samples=48):
    if len(hand) not in (13,14) or type(samples) is not int or not 1<=samples<=256:
        raise ValueError('invalid opening search input')
    counts=Counter(hand)
    if any(type(c) is not int or not 0<=c<27 or n>4 for c,n in counts.items()):
        raise ValueError('invalid opening hand')
    # Hypothetical draws sampled from tiles unknown to this player, never the
    # actual wall or opponents. Shared draw sequences reduce comparison noise.
    unknown=[c for c in range(27) for _ in range(4-counts[c])]
    seed=int.from_bytes(hashlib.sha256(bytes(sorted(hand))).digest()[:8],'big')
    rng=random.Random(seed);draws=[]
    for _ in range(samples):
        shuffled=unknown[:];rng.shuffle(shuffled);draws.append(shuffled[:16])
    candidates=[]
    for suit in range(3):
        costs=[];turns=[];shantens=[]
        for sequence in draws:
            cards=hand[:];used=0
            # A14-tile snapshot already has a discard opportunity. Clear one
            # lack tile now; drawing first would fabricate a15-tile hand.
            if len(cards)==14 and any(c//9==suit for c in cards):
                cards.remove(next(c for c in cards if c//9==suit))
            while any(c//9==suit for c in cards) and used<len(sequence):
                cards.append(sequence[used]);used+=1
                cards.remove(next(c for c in cards if c//9==suit))
            if any(c//9==suit for c in cards):
                xt=8;outs=0
            elif len(cards)==14:
                options=best_discards(cards,0,with_ukeire=True)
                chosen=min(options,key=lambda o:(o['xiangting_after'],-o['ukeire']))
                xt=chosen['xiangting_after'];outs=chosen['ukeire']
            else:
                xt=xiangting(cards,0)
                visible=Counter(hand);visible.update(sequence[:used])
                outs=ukeire(cards,0,visible=visible)
            turns.append(used);shantens.append(xt)
            # This is a comparison surrogate, not a predicted real win time.
            costs.append(used+3*max(0,xt)-.025*outs)
        candidates.append({'suit':suit,'cost_score':sum(costs)/samples,
            'mean_clearing_turns':sum(turns)/samples,'mean_after_shanten':sum(shantens)/samples})
    selected=min(candidates,key=lambda c:(c['cost_score'],c['mean_clearing_turns'],c['suit']))
    return {'suit':selected['suit'],'samples':samples,'candidates':candidates,
        'basis':'uniform public-unknown hypothetical draws; heuristic progress cost, not real hu probability'}

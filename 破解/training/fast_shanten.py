"""Exact shanten acceleration, explicitly scoped to offline workers.

Enumerate suit-local (meld, head) -> maximum taatsu frontiers, then combine
groups under the existing global meld/taatsu limit. Extra taatsu can always
be left unused, so only the maximum for each (meld, head) is needed.
"""
from functools import lru_cache
from contextlib import contextmanager
from pathlib import Path
import sys
from engine.mj_engine import counts_of


@contextmanager
def offline_acceleration():
    """Patch both historical engine aliases and restore on every exit."""
    srv=str(Path(__file__).resolve().parents[1]/'srv')
    if srv not in sys.path:sys.path.insert(0,srv)
    from engine import mj_engine as engine
    from srv import decider
    modules={id(m):m for m in (engine,decider.E)}
    originals=[(m,m._xiangting_cached) for m in modules.values()]
    try:
        for m,_ in originals:m._xiangting_cached=_xiangting_cached
        yield
    finally:
        for m,original in originals:m._xiangting_cached=original


@lru_cache(maxsize=100000)
def _options(counts,numbered):
    pos=next((i for i,c in enumerate(counts) if c),None)
    if pos is None:return ((0,0,0),)
    choices=[((pos,),0,0,0)]
    if counts[pos]>=3:choices.append(((pos,pos,pos),1,0,0))
    if counts[pos]>=2:
        choices.extend([((pos,pos),0,1,0),((pos,pos),0,0,1)])
    if numbered:
        if pos<=6 and counts[pos+1] and counts[pos+2]:choices.append(((pos,pos+1,pos+2),1,0,0))
        if pos<=7 and counts[pos+1]:choices.append(((pos,pos+1),0,1,0))
        if pos<=6 and counts[pos+2]:choices.append(((pos,pos+2),0,1,0))
    best={}
    for remove,dm,dt,dh in choices:
        rest=list(counts)
        for i in remove:rest[i]-=1
        for m,t,h in _options(tuple(rest),numbered):
            m+=dm;h+=dh
            if m>4 or h>1:continue
            t=min(t+dt,4-m);key=(m,h)
            best[key]=max(best.get(key,-1),t)
    return tuple((m,t,h) for (m,h),t in sorted(best.items()))


def xiangting(hand,meld_k=0):
    if type(meld_k) is not int or not 0<=meld_k<=4:raise ValueError('legal meld count required')
    return _xiangting_cached(tuple(counts_of(hand)),meld_k)


@lru_cache(maxsize=200000)
def _xiangting_cached(counts,meld_k):
    limit=4-meld_k;frontier={(0,0):0}
    for group,numbered in ((counts[:9],True),(counts[9:18],True),(counts[18:27],True),(counts[27:],False)):
        joined={}
        for (m,h),t in frontier.items():
            for gm,gt,gh in _options(tuple(group),numbered):
                nm,nh=m+gm,h+gh
                if nm>limit or nh>1:continue
                nt=min(t+gt,limit-nm);key=(nm,nh)
                joined[key]=max(joined.get(key,-1),nt)
        frontier=joined
    normal=8-max(2*(meld_k+m)+t+h for (m,h),t in frontier.items())
    if meld_k==0 and sum(counts) in (13,14):normal=min(normal,6-sum(c//2 for c in counts))
    return normal

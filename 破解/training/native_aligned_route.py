"""Offline route execution experiment: preserve Native once already pure.

Every own physical tile must match the flush target, including open melds.
The target cannot be the declared lack. In that state every legal own action
preserves the route, so the normal value-aware decision can remain in charge.
Mixed hands still use the exact fixed-route executor. Wins remain Native advice.
"""
from collections import Counter
from .native_route_policy import NativeRoutePolicy,code,N,BASE
from .native_route_table import OfflineNativeRouteTablePolicy


def already_pure(obs,suit):
    s=N._canonical_state(obs)
    if type(s.get('dingque_suit')) is not int or s['dingque_suit'] not in range(3) or s['dingque_suit']==suit:return False
    hand=[code(t) for t in s.get('hand') or []];groups=s.get('melds') or [];physical=list(hand)
    if len(hand)+3*len(groups) not in (13,14):return False
    for m in groups:
        g=[code(t) for t in m.get('tiles') or []]
        if len(g) not in (3,4) or len(set(g))!=1:return False
        physical.extend(g)
    return bool(physical) and all(t//9==suit for t in physical) and max(Counter(physical).values())<=4


class NativeAlignedRoutePolicy(NativeRoutePolicy):
    def __call__(self,obs,legal):
        if (obs['state'].get('my_index')==self.hero and self.route['mode']=='flush'
                and already_pure(obs,self.route['suit'])):
            return BASE.RecordedNativePolicy.__call__(self,obs,legal)
        return super().__call__(obs,legal)


class OfflineAlignedRouteTablePolicy(OfflineNativeRouteTablePolicy,NativeAlignedRoutePolicy):
    """Same once-per-hand cash table, with the source-bound aligned executor."""

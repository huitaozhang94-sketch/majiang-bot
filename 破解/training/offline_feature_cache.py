"""Scoped exact memoization for offline replay with frozen dependencies.

Initialize room-rule adapters before entering. Do not reload or mutate modules
inside the context. This has no startup hook and is never enabled by live code.
"""
from collections import OrderedDict
from contextlib import contextmanager


def _freeze(value):
    kind=type(value)
    if kind is dict:
        if any(type(key) is not str for key in value):raise TypeError('uncacheable keys')
        return ('dict',tuple((key,_freeze(value[key])) for key in sorted(value)))
    if kind is list:return ('list',tuple(_freeze(item) for item in value))
    if kind is float:return ('float',value.hex())
    if kind in (str,int,bool,type(None)):return (kind.__name__,value)
    raise TypeError('uncacheable input type')


@contextmanager
def offline_feature_cache(*,maxsize=4096):
    if type(maxsize) is not int or maxsize<1:raise ValueError('Positive cache size required')
    from . import action_successors as actions,evening_action_features as features
    original,original_helpers=features.features,actions.helpers
    helper_values=original_helpers()
    cache=OrderedDict()
    stats=dict(hits=0,misses=0,uncacheable=0,entries=0,helper_calls=0)

    def helpers():
        stats['helper_calls']+=1
        return helper_values

    def memoized(public,action):
        try:key=(_freeze(public),_freeze(action))
        except (TypeError,RecursionError):
            stats['uncacheable']+=1
            return original(public,action)
        if key in cache:
            stats['hits']+=1
            cache.move_to_end(key)
            return list(cache[key])
        # Exceptions are never cached, and no input is reconstructed or coerced.
        value=original(public,action)
        cache[key]=tuple(value)
        cache.move_to_end(key)
        if len(cache)>maxsize:cache.popitem(last=False)
        stats['misses']+=1
        stats['entries']=len(cache)
        return list(value)

    try:
        actions.helpers,features.features=helpers,memoized
        yield stats
    finally:
        actions.helpers,features.features=original_helpers,original

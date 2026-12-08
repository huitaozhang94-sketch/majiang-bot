"""Explicit offline-only memoization of unchanged structural engine functions.

No pipeline imports this context automatically. It patches only the two known
engine module objects and, if requested and recognized, environment.is_hu.
Use in a single-threaded offline worker: the module aliases are process-global.
Each context owns bounded per-engine caches; nested contexts restore the exact
previous functions. Cache lifetime is that of the returned session object.
"""
from contextlib import contextmanager
from functools import lru_cache,wraps
from pathlib import Path
import sys

VERSION='offline-structural-waits-cache-v1'


def _key(args,kwargs,totals):
    # Do not consume iterators, coerce numeric types or validate exotic objects:
    # their original value/error behavior belongs to the reference function.
    if (len(args)>2 or kwargs.keys()-{'hand','meld_k'}
            or (args and 'hand' in kwargs) or (len(args)>1 and 'meld_k' in kwargs)
            or (not args and 'hand' not in kwargs)):
        return None
    hand=args[0] if args else kwargs['hand']
    meld=args[1] if len(args)>1 else kwargs.get('meld_k',0)
    if type(hand) is not list or type(meld) is not int or not 0<=meld<=4:
        return None
    if len(hand)+3*meld not in totals:return None
    counts=[0]*34
    for tile in hand:
        if type(tile) is not int or not 0<=tile<34:return None
        counts[tile]+=1
        if counts[tile]>4:return None
    return tuple(sorted(hand)),meld


class _EngineCache:
    def __init__(self,module,hu_maxsize,waits_maxsize):
        self.module=module
        self.original_hu=module.is_hu
        self.original_waits=module.waits_by_discard

        @lru_cache(maxsize=hu_maxsize)
        def hu_result(hand,meld):
            return self.original_hu(list(hand),meld)

        @lru_cache(maxsize=waits_maxsize)
        def waits_result(hand,meld):
            result=self.original_waits(list(hand),meld)
            return tuple((discard,tuple(waits)) for discard,waits in result.items())

        @wraps(self.original_hu)
        def is_hu(*args,**kwargs):
            key=_key(args,kwargs,(14,))
            return self.original_hu(*args,**kwargs) if key is None else hu_result(*key)

        @wraps(self.original_waits)
        def waits_by_discard(*args,**kwargs):
            key=_key(args,kwargs,(13,14))
            if key is None:return self.original_waits(*args,**kwargs)
            # Never expose an LRU-owned container, even on the initial miss.
            return {discard:list(waits) for discard,waits in waits_result(*key)}

        is_hu._offline_fast_waits_original=self.original_hu
        self.is_hu=is_hu;self.waits_by_discard=waits_by_discard
        self.hu_result=hu_result;self.waits_result=waits_result

    def cache_info(self):
        return {'is_hu':self.hu_result.cache_info()._asdict(),
                'waits_by_discard':self.waits_result.cache_info()._asdict()}


class _Session:
    def __init__(self,caches):
        self.caches=caches;self.active=False;self.environment_alias_patched=False

    def cache_info(self):
        return {'schema':VERSION,'active':self.active,
                'environment_alias_patched':self.environment_alias_patched,
                'engines':{cache.module.__name__:cache.cache_info() for cache in self.caches}}


def _known_alias(candidate,current):
    while True:
        if candidate is current:return True
        current=getattr(current,'_offline_fast_waits_original',None)
        if current is None:return False


@contextmanager
def offline_cache(hu_maxsize=50000,waits_maxsize=10000,patch_environment=False):
    """Opt in for one worker; yield per-engine bounded-cache counters.

    Only physical plain-list hands with integer tile codes 0..33, <=4 copies,
    integer meld count 0..4 and the appropriate 13/14-equivalent length enter
    the caches. Every other call falls through with its original arguments.
    This accepts no observations, opponent hands, world objects or wall input.
    """
    if (type(hu_maxsize) is not int or hu_maxsize<1
            or type(waits_maxsize) is not int or waits_maxsize<1
            or type(patch_environment) is not bool):
        raise ValueError('positive integer cache limits and explicit bool environment option required')
    from engine import mj_engine as engine
    srv=str(Path(__file__).resolve().parents[1]/'srv')
    if srv not in sys.path:sys.path.insert(0,srv)
    from srv import decider
    modules=list({id(module):module for module in (engine,decider.E)}.values())
    caches=[_EngineCache(module,hu_maxsize,waits_maxsize) for module in modules]
    session=_Session(caches)
    environment=None;environment_original=None
    if patch_environment:
        from . import environment
        environment_original=environment.is_hu
    try:
        for cache in caches:
            cache.module.is_hu=cache.is_hu
            cache.module.waits_by_discard=cache.waits_by_discard
        if environment is not None:
            engine_cache=next(cache for cache in caches if cache.module is engine)
            if _known_alias(environment_original,engine_cache.original_hu):
                environment.is_hu=engine_cache.is_hu
                session.environment_alias_patched=True
        session.active=True
        yield session
    finally:
        if session.environment_alias_patched:environment.is_hu=environment_original
        for cache in reversed(caches):
            cache.module.is_hu=cache.original_hu
            cache.module.waits_by_discard=cache.original_waits
        session.active=False

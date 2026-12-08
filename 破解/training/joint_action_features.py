"""Public encodings for complete non-win and ron action labels.

The two supported source encoders keep their existing feature semantics.
This module adds scope flags and zero padding, not Hu/pass execution authority.
"""
import math
import numpy as np
from . import full_action_features as F,terminal_features as H

FEATURE_VERSION='joint-full-action-and-ron-public-v1'
RON_START=3+len(F.FEATURE_NAMES)-1
FEATURE_NAMES=['bias','scope_nonwin','scope_ron']+['nonwin_'+n for n in F.FEATURE_NAMES[1:]]+['ron_'+n for n in H.FEATURE_NAMES[1:]]
SOURCE_FEATURE_VERSIONS={'nonwin':F.FEATURE_VERSION,'ron':'terminal_features_public89_fixed_source_hash_required'}


def inputs(vectors):
    if not isinstance(vectors,list) or not vectors:raise ValueError('nonempty joint public vectors required')
    for x in vectors:
        if (not isinstance(x,list) or len(x)!=len(FEATURE_NAMES) or x[0]!=1
            or any(type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1 for v in x)
            or x[1:3] not in ([1.,0.],[0.,1.])):raise ValueError('bounded explicit joint public scope required')
        if x[1]:
            if any(v!=0 for v in x[RON_START:]) or any(v<0 for v in x[3:RON_START]):
                raise ValueError('nonwin scope must contain only nonwin features')
        elif any(v!=0 for v in x[3:RON_START]):raise ValueError('ron scope must contain only ron features')
    return np.asarray(vectors,dtype=float)


def features(observation,action):
    available={('guo' if str(a).lower()=='pass' else str(a).lower()) for a in observation.get('available') or []}
    if {'hu','guo'}<=available:
        if action.get('type') not in ('hu','guo'):raise ValueError('explicit legal ron accept/pass candidate required')
        raw=H.features(observation,action)
        result=[1.,0.,1.]+[0.]*(len(F.FEATURE_NAMES)-1)+raw[1:]
    else:
        raw=F.features(observation,action)
        result=[1.,1.,0.]+raw[1:]+[0.]*(len(H.FEATURE_NAMES)-1)
    inputs([result]);return result

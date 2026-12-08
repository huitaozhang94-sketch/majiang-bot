"""Label-side future draw variance only; NOT an opponent belief sampler.

Current concealed opponent hands stay fixed. This does not define a public
posterior over hidden hands and is never a production policy input.
"""
import copy
import random
from .net_environment import NetBloodBattleEnv
from .payout_labels import public_observation
from .terminal_targets import root_digest


def sample_future_wall(env,seed):
    if not isinstance(env,NetBloodBattleEnv) or type(seed) is not int:
        raise ValueError('net environment and explicit integer draw-sampling seed required')
    env.assert_invariants();identity=root_digest(env);public=public_observation(env)
    result=copy.deepcopy(env);random.Random(seed).shuffle(result.wall)
    result.assert_invariants()
    if (public_observation(result)!=public or result.hands!=env.hands
        or result.legal_actions()!=env.legal_actions() or root_digest(env)!=identity):
        raise ValueError('future wall sampling changed current public state or hands')
    return result

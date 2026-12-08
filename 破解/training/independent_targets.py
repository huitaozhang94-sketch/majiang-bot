"""Pre-outcome sampled action pools for independent native-policy training."""
from .full_action_targets import candidate_root as nonwin_root
from .terminal_targets import action_pool
from .phase_sampling import sampling_key

KINDS=('discard_ev','own_kong','meld_response','ron_offer')


def candidate_root(env):
    if not env.terminal and env.stage=='hu_response':
        pool=action_pool(env)
        if len(pool)!=2 or {a['type'] for a in pool}!={'hu','guo'}:
            raise ValueError('complete legal ron accept/pass pool required')
        return {'kind':'ron_offer','pool':pool}
    return nonwin_root(env)


def phase_key(kind,remaining):
    if kind not in KINDS:raise ValueError('supported independent root kind required')
    return kind,sampling_key('discard_ev',remaining)[1]

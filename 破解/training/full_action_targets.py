"""Unready and meld-decision coverage for full native-continuation labels."""
import copy
from engine import mj_engine as E
from .net_environment import NetBloodBattleEnv


def candidate_root(env):
    """All legal alternatives; no hidden outcome or baseline-based pruning."""
    if not isinstance(env,NetBloodBattleEnv) or env.terminal:return None
    legal=env.legal_actions()
    if len(legal)<2 or any(a['type'] in ('hu','zimo') for a in legal):return None
    if env.stage=='meld_response':
        if (not {'peng','guo'}<={a['type'] for a in legal}
            or any(a['type'] not in ('peng','gang','guo') for a in legal)):
            raise ValueError('complete native meld-response menu required')
        return {'kind':'meld_response','pool':copy.deepcopy(legal)}
    if env.stage!='discard' or not env._clean(env.current_player):return None
    if any(a['type'] not in ('discard','gang') for a in legal):raise ValueError('unsupported own-turn menu')
    if any(a['type']=='gang' for a in legal):return {'kind':'own_kong','pool':copy.deepcopy(legal)}
    shanten=[];hand=env.hands[env.current_player];mk=len(env.melds[env.current_player])
    for action in legal:
        rest=list(hand);rest.remove(action['tile']);shanten.append(E.xiangting(rest,mk))
    if max(shanten)<=0:return None  # Pure ready alternatives belong to old cohort.
    return {'kind':'discard_ev','pool':copy.deepcopy(legal),
        'minimum_post_discard_shanten':min(shanten),'maximum_post_discard_shanten':max(shanten)}

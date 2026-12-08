"""Public pre-outcome sampling including pure ready discard alternatives."""
import copy
from engine.mj_engine import xiangting


def candidate_root(env):
    if env.terminal:return None
    legal=env.legal_actions()
    if len(legal)<2 or any(a['type']=='zimo' for a in legal):return None
    if env.stage=='hu_response':
        if {a['type'] for a in legal}!={'hu','guo'}:raise ValueError('complete legal Hu/pass window required')
        return {'kind':'ron_offer','readiness':'ready','pool':copy.deepcopy(legal)}
    if env.stage=='meld_response':
        if not {'peng','guo'}<={a['type'] for a in legal}:raise ValueError('complete Peng/pass alternatives required')
        return {'kind':'meld_response','readiness':'response','pool':copy.deepcopy(legal)}
    if env.stage!='discard' or not env._clean(env.current_player):return None
    if any(a['type'] not in ('discard','gang') for a in legal):raise ValueError('complete discard/kong window required')
    if any(a['type']=='gang' for a in legal):return {'kind':'own_kong','readiness':'own_kong','pool':copy.deepcopy(legal)}
    hand=env.hands[env.current_player];mk=len(env.melds[env.current_player]);shanten=[]
    for a in legal:
        rest=list(hand);rest.remove(a['tile']);shanten.append(xiangting(rest,mk))
    return {'kind':'discard_ev','readiness':'ready' if min(shanten)<=0 else 'unready','pool':copy.deepcopy(legal)}

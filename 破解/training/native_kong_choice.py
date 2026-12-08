"""Offline comparison of a native own-turn Kong/Pass menu through termination.

Passing this menu grants the existing discard decision without consuming a
draw. Each branch uses the same complete sampled world and continuation policy.
"""
import copy

from .action_successors import public_state
from .combined_pass_environment import CombinedPassEnvironment, RESPONSE_SEMANTICS
from .net_roots import _branch
from .fast_shanten import offline_acceleration


def prepare_offer(body):
    if not isinstance(body, dict) or not isinstance(body.get('state'), dict):
        raise ValueError('native public state required')
    menu = {'guo' if action == 'pass' else action for action in body.get('available') or []}
    if menu != {'gang', 'guo'}:
        raise ValueError('explicit own-turn Kong/Pass menu required')
    state, _ = public_state(body)
    if state.get('is_my_turn') is not True or len(state['hand']) + 3 * len(state['melds']) != 14:
        raise ValueError('complete own-turn hand required')
    from tile_state import tile_code
    drawn = tile_code(state.get('drawn_tile'))
    phase = state.get('has_drawn')
    if phase is not None and type(phase) is not bool:
        raise ValueError('invalid draw phase')
    if phase is False or (drawn is None and phase is not True):
        raise ValueError('confirmed draw phase required')
    if drawn is not None and drawn not in [tile_code(t) for t in state['hand']]:
        raise ValueError('drawn tile absent from hand')
    state['has_drawn'] = True
    return {'state': state, 'available': ['gang', 'guo'], 'room': body.get('room')}


def compare_choices(initial, hero, *, policy, max_steps=2000):
    if (not isinstance(initial, CombinedPassEnvironment) or initial.stage != 'discard'
            or initial.current_player != hero or not initial.drawn or initial.terminal):
        raise ValueError('confirmed combined-pass own-draw continuation root required')
    if initial.ledger or any(initial.scores):
        raise ValueError('zero-continuation ledger required; retain previous Kong liabilities separately')
    legal = initial.legal_actions()
    if any(action['type'] == 'zimo' for action in legal):
        raise ValueError('self-draw decision requires its own Hu/continue comparison')
    kongs = [action for action in legal if action['type'] == 'gang']
    discards = [action for action in legal if action['type'] == 'discard']
    if not kongs or not discards:
        raise ValueError('both legal Kong and subsequent discard choices required')
    observation = copy.deepcopy(initial.observe())
    observation['available'] = ['discard']
    observation['legal_actions'] = copy.deepcopy(discards)
    for key in ('pending_actions', 'pending', 'actions'):
        if isinstance(observation['state'].get(key), list):
            observation['state'][key] = ['discard']
    paths = []
    with offline_acceleration():
        after_pass = policy(observation, copy.deepcopy(discards))
        if after_pass not in discards:
            raise ValueError('pass must continue with a legal discard selected by the continuation policy')
        actions = [({'type': 'guo'}, after_pass)] + [(action, action) for action in kongs]
        for request_action, simulated_action in actions:
            terminal = _branch(initial, hero, simulated_action, policy, max_steps)
            paths.append({'request_action': copy.deepcopy(request_action),
                          'first_simulated_action': copy.deepcopy(simulated_action),
                          'terminal': terminal})
    return {'complete': True, 'paths': paths, 'response_semantics': RESPONSE_SEMANTICS,
            'pass_draws_consumed': 0, 'scope': 'complete sampled-world continuation cash',
            'real_game_calibrated': False, 'production_recommendation': None}

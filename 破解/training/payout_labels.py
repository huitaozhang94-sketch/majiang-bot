"""Counterfactual immediate-response labels; never used by live decision code."""
import copy
from engine.draw_context import SCHEMA, current_draw_tile
from .public_win_search import _canonical_state
from .net_environment import NetBloodBattleEnv
from . import payout_risk as P


def public_observation(env):
    """Expose an actually observed replacement event, never concealed tiles."""
    obs = env.observe()
    state = obs['state']
    state['round_number'] = 1  # One independent simulated deal.
    # Only public actor draw metadata is consulted; no opponent hand or wall.
    if (env.stage == 'discard' and env.drawn and env.last_kong
            and env.last_kong['player'] == env.current_player
            and env.last_draw_player == env.current_player):
        canonical = _canonical_state(obs)
        code = lambda t: t['suit'] * 9 + t['rank'] - 1
        state['rule_context'] = {'current_draw': {
            'schema': SCHEMA, 'seat': env.current_player, 'round': 1,
            'hand': sorted(map(code, canonical['hand'])),
            'melds': sorted(sorted(map(code, m['tiles'])) for m in canonical['melds']),
            'tile': env.last_draw_tile, 'replacement': True}}
        if current_draw_tile(_canonical_state(obs)) != env.last_draw_tile:
            raise ValueError('simulated public replacement evidence did not bind')
    return obs


def immediate_loss(env, tile):
    """Resolve every actual ron response, accounting only ron and transfer.

    Automatic next-draw exhaustion can also settle dajiao/refunds; those are
    explicitly excluded from this immediate payout target, not mislabeled ron.
    """
    if not isinstance(env, NetBloodBattleEnv) or env.rules.base_score != 1 or env.rules.max_multiplier != 32:
        raise ValueError('label requires explicit base1 cap32 net settlement')
    action = {'type': 'discard', 'tile': tile}
    if env.stage != 'discard' or action not in env.legal_actions():
        raise ValueError('legal own discard root required')
    branch = copy.deepcopy(env)
    actor, start = branch.current_player, len(branch.ledger)
    branch.step(action)
    responses = 0
    while not branch.terminal and branch.stage == 'hu_response':
        responses += 1
        if responses > 3:
            raise ValueError('invalid response window')
        branch.step({'type': 'hu'})
    payments = [e for e in branch.ledger[start:] if e['reason'] in ('hu', 'call_transfer')]
    if any(e['payer'] != actor for e in payments):
        raise ValueError('unrelated payment in immediate response')
    loss = sum(e['amount'] for e in payments)
    if not 0 <= loss <= P.MAX_LOSS or sum(branch.scores) != 0:
        raise ValueError('payout ledger outside label contract')
    return {'loss': loss, 'ron_count': responses,
            'ron_loss': sum(e['amount'] for e in payments if e['reason'] == 'hu'),
            'call_transfer_loss': sum(e['amount'] for e in payments if e['reason'] == 'call_transfer')}


def root_rows(env, hand_id, root_id):
    """All clean-hand discard alternatives; positive labels use hidden sim only."""
    if env.stage != 'discard':
        return []
    legal = env.legal_actions()
    if any(a['type'] == 'zimo' for a in legal) or not env._clean(env.current_player):
        return []
    choices = [a for a in legal if a['type'] == 'discard']
    if len(choices) < 2:
        return []
    state = _canonical_state(public_observation(env))
    result = []
    for a in choices:
        public = P.public_features(state, a['tile'])
        label = immediate_loss(env, a['tile'])
        if public['hard_zero'] and label['loss']:
            raise ValueError('public physical exclusion contradicts exact simulated ron')
        result.append(dict(public, **label, tile=a['tile'], hand_id=hand_id,
                           root_id=root_id, label_semantics=P.LABEL))
    return result

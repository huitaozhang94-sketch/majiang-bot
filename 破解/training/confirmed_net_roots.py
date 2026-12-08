"""Versioned full-terminal public roots under the confirmed combined-pass rule.

The sampling/ledger checks below derive from net_roots.py SHA256
7f997a0679851e8af62fe6a3d7ce25d485fc3f5c3461223a90d6cc3bedbb2ae8.
Only the environment factory, pass-history restoration and metadata differ.
Terminal branches and accounting reuse the original implementations directly.
"""
import copy
import math
import statistics

from . import net_roots as N
from . import real_case_curriculum as C
from .combined_pass_environment import CombinedPassEnvironment, RESPONSE_SEMANTICS
from .confirmed_pass_environment import RULES, PASSED_WIN
from .fast_shanten import offline_acceleration
from .net_environment import NetRulesConfig
from .net_terminal import restore_kong_liabilities
from .public_win_search import public_case
from .runner import live_baseline_action

VERSION = 'confirmed-combined-public-terminal-roots-v1'
PARENT_ROOT_SOURCE_SHA256 = '7f997a0679851e8af62fe6a3d7ce25d485fc3f5c3461223a90d6cc3bedbb2ae8'
_branch = N._branch


class ConfirmedRootEnvironment(CombinedPassEnvironment):
    def _record_passed_win(self, player, zimo=False):
        super()._record_passed_win(player, zimo)
        # The reused terminal branch resolves earlier Ron responders directly.
        # Their Guo must have the same effect as CombinedPassEnvironment.step.
        if self.stage == 'hu_response' and not zimo:
            self._combined_pass_seats.add(player)

    def _ron_allowed(self, player, code):
        if player in self._combined_pass_seats:
            return False
        return super()._ron_allowed(player, code)


def _rules(value):
    """Extended rule dictionaries must be constructed by their owning class."""
    configuration = RULES if value is None else value
    rules = NetRulesConfig(**configuration) if isinstance(configuration, dict) else configuration
    if not isinstance(rules, NetRulesConfig) or rules.passed_win != PASSED_WIN:
        raise ValueError('Confirmed roots require explicit higher_until_draw net rules')
    return rules


def _environment_contract(environment_class, rules):
    if not isinstance(environment_class, type) or not issubclass(environment_class, ConfirmedRootEnvironment):
        raise ValueError('environment_class must extend ConfirmedRootEnvironment')
    if environment_class is ConfirmedRootEnvironment and type(rules) is not NetRulesConfig:
        raise ValueError('A rules subclass requires its explicit environment_class')
    return environment_class.__module__ + '.' + environment_class.__qualname__


def _restore_response_history(env, case, history):
    if history is None:
        env._combined_pass_seats = set()
        return 'fresh_offer_assumption'
    if (not isinstance(history, dict) or history.get('complete') is not True
            or history.get('public_sha256') != C.public_input_sha(case, include_verification=True)):
        raise C.RootRejected('unbound_combined_pass_history')
    seats = history.get('seats')
    if (not isinstance(seats, list) or any(type(p) is not int or p not in range(4) for p in seats)
            or len(seats) != len(set(seats))):
        raise C.RootRejected('invalid_combined_pass_history')
    if seats:
        if env.pending is None:
            raise C.RootRejected('combined_pass_history_without_offer')
        excluded = {env.current_player, env.pending['source'], *env.winners}
        if any(p in excluded or env.passed_win_values[p] is None for p in seats):
            raise C.RootRejected('inconsistent_combined_pass_history')
    env._combined_pass_seats = set(seats)
    env.responses = [p for p in env.responses if p not in env._combined_pass_seats]
    return 'bound_response_history'


def _kong_payments(env, case, history):
    kongs = {(p, meld[0], kind) for p in range(4)
             for meld, kind in zip(env.melds[p], env.meld_kinds[p]) if kind != 'peng'}
    if not kongs:
        if history and history.get('events'):
            raise C.RootRejected('unexpected_historical_kong_ledger')
        return []
    if (not isinstance(history, dict) or history.get('complete') is not True
            or history.get('public_sha256') != C.public_input_sha(case, include_verification=True)):
        raise C.RootRejected('missing_or_unbound_historical_kong_ledger')
    events = history.get('events')
    if not isinstance(events, list):
        raise C.RootRejected('missing_historical_kong_events')
    covered = []
    entries = []
    for event in events:
        if not isinstance(event, dict):
            raise C.RootRejected('invalid_historical_kong_event')
        identity = (event.get('player'), event.get('tile'), event.get('kind'))
        covered.append(identity)
        if identity not in kongs:
            raise C.RootRejected('historical_kong_not_in_public_melds')
        if not isinstance(event.get('payments'), list) or not event['payments']:
            raise C.RootRejected('missing_historical_kong_payments')
        for payment in event['payments']:
            if not isinstance(payment, dict) or payment.get('receiver') != event['player']:
                raise C.RootRejected('historical_kong_recipient_mismatch')
            entries.append(copy.deepcopy(payment))
    if len(covered) != len(set(covered)) or set(covered) != kongs:
        raise C.RootRejected('historical_kong_coverage_mismatch')
    return entries


def sample_net_root(value, seed, rules=None, *, kong_history=None,
                    winner_inventory=None, combined_pass_history=None,
                    environment_class=ConfirmedRootEnvironment):
    """Sample a root without importing prior opponents' private data as features.

    A supplied combined_pass_history is bound to this public snapshot and is
    simulator bookkeeping only. Omitting it starts a fresh offered-tile
    comparison and explicitly reports that assumption. It does not certify
    that a historical offer had no earlier responses.
    """
    rules = _rules(rules)
    environment_contract = _environment_contract(environment_class, rules)
    case = public_case(value)
    state = case['observation']
    thresholds = state.get('passed_win_values')
    if (not isinstance(thresholds, list) or len(thresholds) != 4
            or any(v is not None and (type(v) not in (int, float) or not math.isfinite(v) or v <= 0)
                   for v in thresholds)):
        raise C.RootRejected('invalid_or_unknown_historical_pass_locks')
    winners = state.get('won_players') or []
    kinds = {}
    if winners:
        if (not isinstance(winner_inventory, dict)
                or winner_inventory.get('public_sha256') != C.public_input_sha(case, include_verification=True)
                or not isinstance(winner_inventory.get('kinds'), dict)):
            raise C.RootRejected('missing_or_unbound_winner_inventory')
        kinds = {p: winner_inventory['kinds'].get(str(p)) for p in winners}
        if set(winner_inventory['kinds']) != {str(p) for p in winners} or any(k not in ('hu', 'zimo') for k in kinds.values()):
            raise C.RootRejected('invalid_winner_inventory')
    env, hero, metadata = C.sample_root(
        case, seed, rules, env_class=environment_class,
        allow_meld_response=True, winner_kinds=kinds)
    env.last_draw_tile = C._tile(state['drawn_tile']) if state.get('drawn_tile') is not None else None
    env.last_draw_player = hero if env.last_draw_tile is not None else None
    env.opening_dealer_turn = False
    history_basis = _restore_response_history(env, case, combined_pass_history)
    entries = _kong_payments(env, case, kong_history)
    try:
        restore_kong_liabilities(env, entries, complete=True)
    except ValueError as error:
        raise C.RootRejected('invalid_historical_kong_ledger', str(error)) from error
    metadata.update(
        schema=VERSION, response_semantics=RESPONSE_SEMANTICS,
        environment_contract=environment_contract,
        response_history_basis=history_basis,
        historical_kong_liabilities_verified=True,
        historical_kong_refunds_reconstructed=True, root_type=env.stage,
        sampler_caveats=[c for c in metadata['sampler_caveats'] if 'past score transfers' not in c])
    metadata['sampler_caveats'].append('hidden allocation is a physical prior, not a calibrated opponent posterior')
    if history_basis == 'fresh_offer_assumption':
        metadata['sampler_caveats'].append('current-offer earlier combined passes assumed empty for this comparison')
    env.assert_invariants()
    return env, hero, metadata


def compare_actions(value, *, world_seeds, rules=None, kong_history=None, winner_inventory=None,
                    combined_pass_history=None, policy=None, max_steps=2000, repeat_order=True,
                    environment_class=ConfirmedRootEnvironment):
    if (not isinstance(world_seeds, list) or not world_seeds
            or any(type(seed) is not int for seed in world_seeds)
            or len(set(world_seeds)) != len(world_seeds) or type(max_steps) is not int or max_steps < 1):
        raise ValueError('Unique integer seeds and positive step limit required')
    rules = _rules(rules)
    environment_contract = _environment_contract(environment_class, rules)
    policy = policy or live_baseline_action
    before = N.source_fingerprint()
    rows, errors = [], []
    actions, metadata = None, None
    with offline_acceleration():
        for seed in world_seeds:
            try:
                env, hero, metadata = sample_net_root(
                    value, seed, rules, kong_history=kong_history,
                    winner_inventory=winner_inventory, combined_pass_history=combined_pass_history,
                    environment_class=environment_class)
                legal = env.legal_actions()
                if actions is None:
                    actions = copy.deepcopy(legal)
                if legal != actions:
                    raise C.RootRejected('root_menu_changed_across_worlds')
                world = C._digest({'hands': env.hands, 'wall': env.wall})
                results = [_branch(env, hero, action, policy, max_steps) for action in actions]
                if repeat_order and seed == world_seeds[0]:
                    reverse = [_branch(env, hero, action, policy, max_steps) for action in reversed(actions)]
                    if results != list(reversed(reverse)):
                        raise C.RootRejected('rollout_order_or_deadline_sensitive')
                rows.append({'seed': seed, 'world_sha256': world, 'results': results})
            except (C.RootRejected, ValueError, AssertionError) as error:
                errors.append({'seed': seed, 'reason': getattr(error, 'reason', type(error).__name__),
                               'detail': str(error)})
    if N.source_fingerprint() != before:
        errors.append({'reason': 'source_changed_during_evaluation'})
    valid = len(rows) == len(world_seeds) and not errors
    estimates = []
    if rows:
        for index, action in enumerate(actions):
            branches = [row['results'][index] for row in rows]
            estimates.append({
                'action': action, 'mean_net_score': statistics.mean(b['net_score'] for b in branches),
                'hu_rate': statistics.mean(b['hu_after_root'] for b in branches),
                'dealin_rate': statistics.mean(b['dealin_after_root'] for b in branches)})
    return {'schema': VERSION, 'valid': valid, 'samples': rows, 'rejections': errors,
            'estimates': estimates, 'source_sha256': before, 'rules': rules.to_dict(),
            'rules_fingerprint': rules.fingerprint(), 'response_semantics': RESPONSE_SEMANTICS,
            'environment_contract': environment_contract,
            'parent_root_source_sha256': PARENT_ROOT_SOURCE_SHA256,
            'metadata': metadata, 'worlds_requested': len(world_seeds), 'complete_worlds': len(rows),
            'all_root_actions_compared': actions, 'production_recommendation': None,
            'real_game_calibrated': False, 'historical_counterfactual_verified': False,
            'scope': 'paired complete conditional-model terminal net under confirmed combined-pass rules'}

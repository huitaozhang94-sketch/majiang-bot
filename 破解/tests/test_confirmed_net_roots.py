import copy

import pytest

from training import confirmed_net_roots as N
from training.combined_pass_environment import CombinedPassEnvironment, RESPONSE_SEMANTICS
from training.environment import tile
from training.net_terminal import terminal_net
from training.policy import baseline_action
from training.real_case_curriculum import RootRejected, public_input_sha
from tests.test_net_roots import case


def public_case(hand=None, **kwargs):
    result = case(hand or [0, 0, 1, 2, 4, 5, 7, 9, 10, 12, 13, 15, 16, 17], **kwargs)
    result['observation']['passed_win_values'] = [None] * 4
    return result


def test_sample_initializes_confirmed_environment_and_reports_fresh_offer_assumption():
    env, hero, metadata = N.sample_net_root(public_case(), 301)
    assert isinstance(env, CombinedPassEnvironment)
    assert env.rules.passed_win == 'higher_until_draw'
    assert env._combined_pass_seats == set()
    assert env.observe()['state']['response_semantics'] == RESPONSE_SEMANTICS
    assert metadata['response_history_basis'] == 'fresh_offer_assumption'
    assert env.assert_invariants()


def test_passing_root_hu_also_cancels_its_peng_and_ming_kong():
    hand = [0, 0, 0, 1, 1, 2, 2, 9, 9, 10, 10, 11, 11]
    value = public_case(hand, own_turn=False, pending=0, source=3, available=['hu', 'guo'])
    env, hero, _ = N.sample_net_root(value, 301)
    assert env.stage == 'hu_response'
    env.step({'type': 'guo'})
    assert hero in env._combined_pass_seats
    assert not env._peng_response_allowed(hero, 0)
    assert not (env.current_player == hero and env.stage == 'meld_response')


def test_priority_ron_prelude_updates_combined_pass_memory():
    hand = [0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    value = public_case(hand, own_turn=False, pending=0, source=3, available=['hu', 'guo'])
    env, hero, _ = N.sample_net_root(value, 301)
    # net_roots._branch records earlier responders directly through this hook.
    env._record_passed_win(hero)
    assert env.passed_win_values[hero] > 0
    assert hero in env._combined_pass_seats
    assert not env._peng_response_allowed(hero, 0)


def test_bound_response_history_survives_root_sampling_and_copy_but_stays_private():
    value = public_case([0, 0, 0, 1, 2, 4, 5, 7, 9, 10, 12, 13, 15],
                        own_turn=False, pending=0, available=['peng', 'gang', 'guo'])
    value['observation']['passed_win_values'][2] = 2
    history = {'complete': True, 'public_sha256': public_input_sha(value, include_verification=True),
               'seats': [2]}
    env, _, metadata = N.sample_net_root(value, 301, combined_pass_history=history)
    assert env._combined_pass_seats == copy.deepcopy(env)._combined_pass_seats == {2}
    assert 2 not in env.responses
    assert not env._peng_response_allowed(2, 0)
    assert not env._ron_allowed(2, 0)
    assert metadata['response_history_basis'] == 'bound_response_history'
    assert '_combined_pass_seats' not in str(env.observe())
    assert 'combined_pass_history' not in str(env.observe())
    env.reset(302)
    assert env._combined_pass_seats == set()
    bad = dict(history, public_sha256='0' * 64)
    with pytest.raises(RootRejected, match='combined_pass_history'):
        N.sample_net_root(value, 301, combined_pass_history=bad)


def test_nonconfirmed_rules_and_invalid_historical_thresholds_are_rejected():
    from training.net_environment import NetRulesConfig
    with pytest.raises(ValueError, match='higher_until_draw'):
        N.sample_net_root(public_case(), 301, rules=NetRulesConfig())
    value = public_case()
    value['observation']['passed_win_values'][1] = -1
    with pytest.raises(RootRejected, match='pass_locks'):
        N.sample_net_root(value, 301)


def test_historical_kong_receipts_only_enter_future_score_when_refunded():
    value = public_case([0, 0, 1, 2, 4, 5, 7, 9, 10, 12, 13])
    state = value['observation']
    state['melds'] = [{'type': 'gang', 'kind': 'an', 'tiles': [tile(8)] * 4, 'from_who': 0}]
    state['remaining_tiles'] = 54
    ledger = {'complete': True, 'public_sha256': public_input_sha(value, include_verification=True),
              'events': [{'player': 0, 'tile': 8, 'kind': 'an', 'payments': [
                  {'id': 'old-kong-1', 'payer': 1, 'receiver': 0, 'amount': 2},
                  {'id': 'old-kong-2', 'payer': 2, 'receiver': 0, 'amount': 2},
                  {'id': 'old-kong-3', 'payer': 3, 'receiver': 0, 'amount': 2}]}]}
    env, hero, _ = N.sample_net_root(value, 301, kong_history=ledger)
    assert env.scores == [0] * 4 and env.ledger == []
    # Place the remainder in the public river to exercise actual exhaustion.
    env.discards[1].extend(env.wall)
    env.wall = []
    env.step({'type': 'discard', 'tile': 13})
    while not env.terminal:
        legal = env.legal_actions()
        env.step({'type': 'guo'} if {'type': 'guo'} in legal else baseline_action(env.observe(), legal))
    result = terminal_net(env, hero)
    assert result['by_reason']['tuishui'] == -6
    assert 'kong' not in result['by_reason']
    assert result['ledger_conserved'] and env.assert_invariants()


def test_all_action_comparison_is_complete_zero_sum_and_discloses_rules():
    result = N.compare_actions(public_case(), world_seeds=[301], policy=baseline_action)
    assert result['valid'], result['rejections']
    assert result['response_semantics'] == RESPONSE_SEMANTICS
    assert result['rules']['passed_win'] == 'higher_until_draw'
    assert len(result['estimates']) == 13
    for branch in result['samples'][0]['results']:
        assert branch['ledger_conserved'] and sum(branch['all_seat_scores']) == 0
        assert branch['historical_kong_liabilities_verified']
    truncated = N.compare_actions(public_case(), world_seeds=[301], policy=baseline_action, max_steps=1)
    assert not truncated['valid'] and truncated['rejections']
    assert truncated['production_recommendation'] is None


def test_terminal_branch_prior_responder_pass_cannot_reappear_as_peng():
    from collections import Counter
    from training.fast_shanten import offline_acceleration
    from training.net_terminal import restore_kong_liabilities
    env = N.ConfirmedRootEnvironment(301, N._rules(None))
    env.hands[1] = [0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    env.hands[3] = [1, 2, 6, 6, 6, 9, 9, 9, 15, 15, 15, 17, 17]
    fixed = Counter(env.hands[1] + env.hands[3] + [0])
    free = [t for t in range(27) for _ in range(4 - fixed[t])]
    env.hands[0], env.hands[2], env.wall = free[:13], free[13:26], free[26:]
    env.discards = [[0], [], [], []]
    env.discard_history = copy.deepcopy(env.discards)
    env.dingque = [2] * 4
    env.stage, env.current_player, env.drawn = 'hu_response', 3, False
    env.pending = {'source': 0, 'tile': 0, 'kind': 'discard'}
    env.responses = []
    restore_kong_liabilities(env, [], complete=True)
    assert env._ron_allowed(1, 0) and env._ron_allowed(3, 0) and env.assert_invariants()
    first_responder_menus = []

    def policy(observation, legal):
        if observation['state']['my_index'] == 1:
            first_responder_menus.append({action['type'] for action in legal})
        if {'type': 'guo'} in legal:
            return {'type': 'guo'}
        return baseline_action(observation, legal)

    with offline_acceleration():
        result = N._branch(env, 3, {'type': 'guo'}, policy, 2000)
    assert first_responder_menus[0] == {'hu', 'guo'}
    assert 'discard' in first_responder_menus[1]
    assert 'peng' not in first_responder_menus[1]
    assert result['ledger_conserved']


class TaggedRootEnvironment(N.ConfirmedRootEnvironment):
    def observe(self, seat=None):
        observation = super().observe(seat)
        observation['state']['test_rule_base_score'] = self.rules.base_score
        return observation


def test_explicit_environment_subclass_and_rules_reach_sample_and_terminal_branches():
    from dataclasses import replace
    rules = replace(N._rules(None), base_score=2)
    hand = [0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    value = public_case(hand, own_turn=False, pending=0, source=3, available=['hu', 'guo'])
    original, _, _ = N.sample_net_root(value, 301)
    sampled, hero, metadata = N.sample_net_root(
        value, 301, rules=rules, environment_class=TaggedRootEnvironment)
    assert type(sampled) is TaggedRootEnvironment
    assert sampled._value(hero, 0) == original._value(hero, 0) * 2
    assert sampled.observe()['state']['test_rule_base_score'] == 2
    contract = __name__ + '.TaggedRootEnvironment'
    assert metadata['environment_contract'] == contract
    calls = []

    def policy(observation, legal):
        assert observation['state']['test_rule_base_score'] == 2
        calls.append(observation['state']['my_index'])
        return baseline_action(observation, legal)

    result = N.compare_actions(value, world_seeds=[301], rules=rules,
                               environment_class=TaggedRootEnvironment, policy=policy)
    assert result['valid'], result['rejections']
    assert calls
    assert result['environment_contract'] == contract
    assert result['metadata']['environment_contract'] == contract
    assert result['rules']['base_score'] == 2
    assert all(branch['ledger_conserved'] for branch in result['samples'][0]['results'])


@pytest.mark.parametrize('environment_class', [CombinedPassEnvironment, object, None])
def test_environment_factory_requires_confirmed_root_subclass(environment_class):
    with pytest.raises(ValueError, match='ConfirmedRootEnvironment'):
        N.sample_net_root(public_case(), 301, environment_class=environment_class)
    with pytest.raises(ValueError, match='ConfirmedRootEnvironment'):
        N.compare_actions(public_case(), world_seeds=[301], environment_class=environment_class)


def test_rules_subclass_requires_explicit_environment_to_preserve_its_contract():
    from training.net_environment import NetRulesConfig

    class SpecializedRules(NetRulesConfig):
        pass

    rules = SpecializedRules(**N.RULES)
    with pytest.raises(ValueError, match='environment_class'):
        N.sample_net_root(public_case(), 301, rules=rules)
    with pytest.raises(ValueError, match='environment_class'):
        N.compare_actions(public_case(), world_seeds=[301], rules=rules)
    env, _, _ = N.sample_net_root(public_case(), 301, rules=rules,
                                 environment_class=TaggedRootEnvironment)
    assert env.rules is rules

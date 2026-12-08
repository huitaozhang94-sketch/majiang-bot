from collections import Counter
from dataclasses import replace
import importlib
import random

import pytest

from training.combined_pass_environment import CombinedPassEnvironment
from training.net_environment import NetRulesConfig


def evening_module():
    name = 'training.evening_room_environment'
    assert importlib.util.find_spec(name) is not None, 'Evening room rule environment is missing'
    return importlib.import_module(name)


def terminal_fixture(env, second_pig=False):
    env.hands = [
        [18],
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9, 9, 10],
        [19] if second_pig else [0, 2, 4, 6, 8, 9, 11, 13, 15, 17, 0, 2, 4],
        [],
    ]
    env.melds = [[] for _ in range(4)]
    env.meld_kinds = [[] for _ in range(4)]
    counts = Counter(tile for hand in env.hands for tile in hand)
    assert all(count <= 4 for count in counts.values())
    env.discards = [[tile for tile in range(27) for _ in range(4 - counts[tile])], [], [], []]
    env.wall = []
    env.dingque = [2] * 4
    env.winners = [3]
    env.stage = 'discard'
    env.current_player = 0
    env.drawn = False
    env.assert_invariants()
    return env


def test_huazhu_only_pays_ready_unwon_player_and_preserves_zero_sum():
    module = evening_module()
    env = terminal_fixture(module.EveningRoomEnvironment(2))
    env._finish(True)
    payments = [entry for entry in env.ledger if entry['reason'] == 'huazhu']
    assert payments == [{'payer': 0, 'receiver': 1, 'amount': 32, 'reason': 'huazhu'}]
    assert all(entry['receiver'] not in (2, 3) for entry in payments)
    assert sum(env.scores) == 0
    env.assert_invariants()


def test_each_flower_pig_pays_the_remaining_ready_player():
    module = evening_module()
    env = terminal_fixture(module.EveningRoomEnvironment(2), second_pig=True)
    env._finish(True)
    assert env.ledger == [
        {'payer': 0, 'receiver': 1, 'amount': 32, 'reason': 'huazhu'},
        {'payer': 2, 'receiver': 1, 'amount': 32, 'reason': 'huazhu'},
    ]
    assert env.scores == [-32, 64, -32, 0]
    env.assert_invariants()


def test_disabled_limit_reproduces_prior_huazhu_dajiao_and_refund_ledger():
    module = evening_module()
    old = terminal_fixture(CombinedPassEnvironment(2, NetRulesConfig(passed_win='higher_until_draw')))
    new = terminal_fixture(module.EveningRoomEnvironment(2, module.EveningRulesConfig(huazhu_ready_only=False)))
    for env in (old, new):
        env._pay(1, 2, 2, 'kong')
        env.kong_payments = list(env.ledger)
        env._finish(True)
        env.assert_invariants()
    assert new.ledger == old.ledger
    assert new.scores == old.scores
    assert new.events == old.events
    assert new._known_room_options() == old._known_room_options()
    assert len([entry for entry in new.ledger if entry['reason'] == 'huazhu']) == 3


def test_enabled_limit_preserves_dajiao_and_historical_kong_refund():
    module = evening_module()
    old = terminal_fixture(CombinedPassEnvironment(2, NetRulesConfig(passed_win='higher_until_draw')))
    new = terminal_fixture(module.EveningRoomEnvironment(2))
    for env in (old, new):
        env._pay(1, 2, 2, 'kong')
        env.kong_payments = list(env.ledger)
        env._finish(True)
    other_payments = lambda env: [entry for entry in env.ledger if entry['reason'] != 'huazhu']
    assert other_payments(new) == other_payments(old)
    assert new.ledger[-1] == {'payer': 2, 'receiver': 1, 'amount': 2, 'reason': 'tuishui'}
    new.assert_invariants()


def test_nonexhaustive_end_does_not_charge_flower_pig():
    env = terminal_fixture(evening_module().EveningRoomEnvironment(2))
    env._finish(False)
    assert env.ledger == []
    assert env.scores == [0, 0, 0, 0]


def test_room_options_and_serialized_rules_carry_the_new_settlement_contract():
    module = evening_module()
    rules = module.EveningRulesConfig()
    env = module.EveningRoomEnvironment(2, rules.to_dict())
    observation = env.observe()
    assert env.rules == rules
    assert env.rules_fingerprint == rules.fingerprint()
    assert observation['room'] == '511135'
    assert observation['state']['room_options']['byChaHuaZhuXianZhi'] == 1
    assert observation['state']['passed_win_rule'] == 'higher_until_draw'
    assert rules.fingerprint() != replace(rules, huazhu_ready_only=False).fingerprint()
    assert rules.fingerprint() != NetRulesConfig(passed_win='higher_until_draw').fingerprint()


@pytest.mark.parametrize('value', [0, 1, None, 'true'])
def test_nonboolean_huazhu_limit_is_rejected(value):
    with pytest.raises(ValueError, match='huazhu'):
        evening_module().EveningRulesConfig(huazhu_ready_only=value)


def test_disabled_limit_matches_old_environment_through_complete_game():
    module = evening_module()
    old = CombinedPassEnvironment(31, NetRulesConfig(passed_win='higher_until_draw'))
    new = module.EveningRoomEnvironment(31, module.EveningRulesConfig(huazhu_ready_only=False))
    rng = random.Random(31)
    for _ in range(600):
        assert new.legal_actions() == old.legal_actions()
        if old.terminal:
            break
        actions = old.legal_actions()
        wins = [action for action in actions if action['type'] in ('hu', 'zimo')]
        action = wins[0] if wins else rng.choice(actions)
        old.step(action)
        new.step(action)
        new.assert_invariants()
    assert new.terminal and old.terminal
    assert new.scores == old.scores
    assert new.ledger == old.ledger
    assert new.winners == old.winners


def test_combined_pass_is_inherited_for_hu_peng_gang_offer():
    from tests.test_combined_pass_environment import fixture

    module = evening_module()
    hand = [0, 0, 0, 1, 1, 2, 2, 9, 9, 10, 10, 11, 11]
    env = fixture(module.EveningRoomEnvironment, hand)
    env.step({'type': 'discard', 'tile': 0})
    assert env.stage == 'hu_response'
    env.step({'type': 'guo'})
    assert env.stage == 'discard'
    assert not any(action['type'] in ('peng', 'gang') and action.get('tile') == 0
                   for action in env.legal_actions())

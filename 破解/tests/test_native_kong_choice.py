import copy
import json
from pathlib import Path

import pytest

from training.native_kong_choice import prepare_offer, compare_choices
from training.combined_pass_environment import CombinedPassEnvironment
from training.confirmed_pass_environment import RULES
from training.environment import tile
from training.policy import baseline_action
from training.real_case_curriculum import sample_root
from training.net_terminal import restore_kong_liabilities
from training.net_environment import NetRulesConfig


def root():
    hand = [0, 1, 2, 4, 5, 7, 9, 10, 12, 13, 15]
    case = {'available': ['gang', 'guo'], 'observation': {
        'hand': [tile(t) for t in hand],
        'melds': [{'type': 'peng', 'tiles': [tile(0)] * 3, 'from_who': 1}],
        'opponent_melds': {}, 'discards': {'1': [tile(0)]}, 'river': [],
        'my_index': 0, 'is_my_turn': True, 'has_drawn': True, 'drawn_tile': tile(0),
        'dingque_suit': 2, 'dingque_suits': [2] * 4, 'remaining_tiles': 55,
        'won_players': [], 'passed_win_values': [None] * 4,
    }}
    env, hero, _ = sample_root(case, 301, NetRulesConfig(**RULES),
                               env_class=CombinedPassEnvironment)
    env.last_draw_tile = 0
    env.last_draw_player = hero
    env.opening_dealer_turn = False
    restore_kong_liabilities(env, [], complete=True)
    return env, hero


def test_native_added_kong_offer_recovers_draw_phase_without_faking_discard_menu():
    path = Path(__file__).resolve().parents[1] / 'diagnostics/20261117-evening16/source_snapshots/decide_20261117.jsonl'
    record = json.loads(path.read_text(encoding='utf8').splitlines()[2775])
    body = record['body']
    before = copy.deepcopy(body)
    observation = prepare_offer(body)
    assert observation['available'] == ['gang', 'guo']
    assert observation['state']['has_drawn'] is True
    assert observation['state']['drawn_tile'] == {'suit': 0, 'rank': 2}
    assert body == before
    conflicting = copy.deepcopy(body)
    conflicting['state']['has_drawn'] = False
    with pytest.raises(ValueError, match='draw'):
        prepare_offer(conflicting)


def test_pass_kong_uses_next_discard_policy_before_complete_terminal_comparison():
    env, hero = root()
    hand_before = list(env.hands[hero])
    observations = []

    def policy(observation, legal):
        observations.append((copy.deepcopy(observation), copy.deepcopy(legal)))
        return baseline_action(observation, legal)

    result = compare_choices(env, hero, policy=policy, max_steps=2000)
    assert result['complete'] is True
    assert {p['request_action']['type'] for p in result['paths']} == {'guo', 'gang'}
    skipped = next(p for p in result['paths'] if p['request_action']['type'] == 'guo')
    assert skipped['first_simulated_action']['type'] == 'discard'
    assert observations[0][0]['available'] == ['discard']
    assert len(observations[0][0]['state']['hand']) == len(hand_before)
    assert {a['type'] for a in observations[0][1]} == {'discard'}
    assert observations[0][0]['legal_actions'] == observations[0][1]
    for path in result['paths']:
        assert path['terminal']['ledger_conserved'] is True
        assert sum(path['terminal']['all_seat_scores']) == 0
    assert env.hands[hero] == hand_before
    assert not env.terminal


def test_incomplete_rollout_cannot_be_reported_as_complete_net_value():
    env, hero = root()
    with pytest.raises(ValueError):
        compare_choices(env, hero, policy=baseline_action, max_steps=1)

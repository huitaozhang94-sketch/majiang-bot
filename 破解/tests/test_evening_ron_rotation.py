from dataclasses import replace
from unittest.mock import patch

import pytest

from srv.room_rules import fingerprint
from tests import test_public_response_environment as menus
from training.observed_ron_environment import ObservedRonEnvironment, ObservedRonRules


def offered(**options):
    with patch.object(menus, 'PublicResponseEnvironment', ObservedRonEnvironment):
        return menus.offered(**options)


def test_winner_across_the_table_retires_and_their_successor_draws():
    env = offered(rival=True)
    next_tile = env.wall[-1]
    env.step({'type': 'guo'})  # P1 declines, P2 accepts the P0 discard.
    env.step({'type': 'hu'})
    assert env.winners == [2]
    assert env.discards[0] == [0]
    assert env.current_player == env.last_draw_player == 3
    assert env.last_draw_tile == next_tile
    assert env.ledger[0]['payer'] == 0 and env.ledger[0]['receiver'] == 2
    assert env.assert_invariants()


@pytest.mark.parametrize(('source', 'earlier', 'claimants', 'kind', 'expected'), [
    (0, [], [3], 'discard', 0),
    (3, [1], [0], 'discard', 2),
    (0, [], [2, 3], 'discard', 1),
    (0, [], [2], 'rob', 1),
])
def test_next_active_seat_including_wrap_and_unobserved_cases(source, earlier, claimants, kind, expected):
    env = ObservedRonEnvironment()
    env.pending = dict(source=source, tile=0, kind=kind)
    env.winners = earlier + claimants
    env.ron_winners = claimants
    assert env._draw_seat_after_ron() == expected


def test_other_option_packet_and_archived_simulator_keep_prior_rotation():
    current = ObservedRonRules()
    old_packet = current.to_dict()
    del old_packet['ordinary_ron_draw']
    old = ObservedRonEnvironment(rules=old_packet)
    assert old.rules == replace(current, ordinary_ron_draw='legacy_discarder')
    assert old.rules.to_dict() == old_packet
    assert old.rules_fingerprint == fingerprint(old_packet) != current.fingerprint()
    assert ObservedRonEnvironment(rules=current.to_dict()).rules == current
    for env in (old, ObservedRonEnvironment(rules=replace(current, huazhu_ready_only=False))):
        env.pending = dict(source=0, kind='discard', tile=2)
        env.winners = env.ron_winners = [2]
        assert env._draw_seat_after_ron() == 1
    with pytest.raises(ValueError, match='ordinary_ron_draw'):
        replace(current, ordinary_ron_draw='unknown')


def test_third_winner_ends_hand_before_any_new_draw():
    env = offered(rival=True)
    env.winners = [1, 3]
    env.current_player, env.responses = 2, []
    wall = env.wall.copy()
    env.step({'type': 'hu'})
    assert env.terminal and env.winners == [1, 3, 2] and env.wall == wall
    assert not any(event['type'] == 'draw' for event in env.events)


def test_earlier_room_uses_its_own_verified_single_winner_rule():
    rules = ObservedRonRules(huazhu_ready_only=False)
    assert rules.ordinary_ron_draw == 'observed_early_single_winner'
    assert rules.fingerprint() != replace(rules, ordinary_ron_draw='observed_single_winner').fingerprint()
    env = ObservedRonEnvironment(rules=rules.to_dict())
    env.pending = dict(source=0, tile=3, kind='discard')
    env.winners = env.ron_winners = [2]
    assert env._draw_seat_after_ron() == 3
    # An unverified options packet must never inherit either evidence set.
    env._known_room_options = lambda: {'byChaHuaZhuXianZhi': 0}
    assert env._draw_seat_after_ron() == 1

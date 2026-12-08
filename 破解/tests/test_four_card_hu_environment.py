from unittest.mock import patch

import pytest

from tests import test_public_response_environment as menus


@pytest.mark.parametrize(('remaining', 'actions'), [(5, {'hu','guo','peng','gang'}), (4, {'hu'}), (0, {'hu'})])
def test_late_mandatory_ron_excludes_passing_and_calling(remaining, actions):
    from training.four_card_hu_environment import FourCardHuEnvironment

    with patch.object(menus, 'PublicResponseEnvironment', FourCardHuEnvironment):
        env = menus.offered()
    env.wall = env.wall[:remaining]
    expected = actions - ({'gang'} if env.hands[env.current_player].count(env.pending['tile']) < 3 else set())
    assert {action['type'] for action in env.legal_actions()} == expected


def test_last_four_selfdraw_menu_and_observed_room_rotation():
    from training.four_card_hu_environment import FourCardHuEnvironment

    env = FourCardHuEnvironment()
    env.stage, env.drawn = 'discard', True
    env.wall = env.wall[:4]
    env.dingque[env.current_player] = 2
    env.hands[env.current_player] = [0,0,0,1,2,3,9,10,11,12,13,14,7,7]
    assert env.legal_actions() == [{'type':'zimo'}]
    assert env._known_room_options()['byBiHuAtFourCard'] == 1
    env.pending = dict(source=0, tile=0, kind='discard')
    env.winners = env.ron_winners = [2]
    assert env._draw_seat_after_ron() == 3

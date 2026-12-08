from training.observed_kong_environment import ObservedKongEnvironment


def test_unsettled_lack_preserves_forced_discard_but_allows_the_other_suits_to_kong():
    env = ObservedKongEnvironment(19, dealer=0)
    env.stage, env.current_player, env.drawn = 'discard', 0, True
    env.hands[0] = [9, 24, 24, 24, 24, 0, 0, 0, 0, 1, 2]
    env.dingque[0] = 2
    env.melds[0] = [[9, 9, 9]]
    original = env.legal_actions()
    assert original == [{'type':'discard','tile':24},
                        {'type':'gang','tile':0,'kind':'an'},
                        {'type':'gang','tile':9,'kind':'bu'}]
    env.wall.clear()
    assert env.legal_actions() == [{'type':'discard','tile':24}]


def test_kong_while_uncleared_does_not_require_exposing_future_tiles():
    env = ObservedKongEnvironment(19, dealer=0)
    env.stage, env.current_player = 'discard', 0
    env.hands[0] = [9, 24, 0, 0, 0, 0, 1, 2]
    env.dingque[0] = 2
    env.drawn = False
    env.melds[0] = [[9, 9, 9], [12, 12, 12]]
    assert env.legal_actions() == [{'type':'discard','tile':24}]

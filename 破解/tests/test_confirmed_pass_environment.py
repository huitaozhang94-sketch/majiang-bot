from training.confirmed_pass_environment import environment,RULES
from training.net_environment import NetBloodBattleEnv


def test_confirmed_factory_is_explicit_and_preserves_old_registered_default():
    old=NetBloodBattleEnv(7);new=environment(7)
    assert old.rules.passed_win=='none'
    assert new.rules.passed_win==RULES['passed_win']=='higher_until_draw'
    assert old.rules.fingerprint()!=new.rules.fingerprint()
    assert old.hands==new.hands and old.wall==new.wall
    assert new.rules.max_multiplier==32 and new.rules.zimo_mode=='add_fan'
    assert new.observe()['state']['passed_win_rule']=='higher_until_draw'

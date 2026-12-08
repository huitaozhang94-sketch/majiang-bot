"""Match the real non-lack peng menu while preserving legacy experiments."""
from collections import Counter
import random
import pytest
from training.environment import BloodBattleEnv
from training.rules import ProfitRulesConfig

PROFILE='experimental-profit-win-choice-v2-peng-clearing'
HAND=[0,1,2,3,4,5,6,7,8,17,17,18,19]


def fixture(profile):
    rules=ProfitRulesConfig(profile=profile)
    env=BloodBattleEnv(1,rules)
    pool=[t for t in range(27) for _ in range(4)]
    for t in HAND+[17]:pool.remove(t)
    rng=random.Random(72);rng.shuffle(pool)
    source=[17]
    for t in pool[:]:
        if t//9!=2 and len(source)<14:source.append(t);pool.remove(t)
    env.hands=[sorted(source),list(HAND),sorted(pool[:13]),sorted(pool[13:26])]
    env.wall=pool[26:];env.dingque=[2,2,2,2]
    env.stage='discard';env.current_player=0;env.drawn=True
    env.assert_invariants()
    assert len(env.wall)==55 and all(len(h)==13+(i==0) for i,h in enumerate(env.hands))
    return env


def test_explicit_new_profile_offers_peng_before_lack_is_cleared():
    env=fixture(PROFILE)
    env.step({'type':'discard','tile':17})
    assert env.current_player==1 and env.stage=='meld_response'
    assert {'type':'peng','tile':17} in env.legal_actions()
    env.step({'type':'peng','tile':17})
    assert env.stage=='discard' and env.drawn is False
    assert all(a['type']=='discard' and a['tile']//9==2 for a in env.legal_actions())
    assert env._can_hu(1) is False
    env.assert_invariants()


def test_legacy_experiment_preserves_its_old_menu_and_fingerprint():
    rules=ProfitRulesConfig()
    assert rules.fingerprint()=='f8d8303fb73fc0d02d0b90d3a7717cea89269964d2af92d30091914a560bb8e9'
    env=fixture(rules.profile)
    env.step({'type':'discard','tile':17})
    assert not any(a['type']=='peng' for a in env.legal_actions())
    assert env.stage=='discard' and env.drawn is True


def test_new_profile_still_forbids_pung_of_the_declared_lack_suit():
    env=fixture(PROFILE);env.dingque[1]=1
    env.step({'type':'discard','tile':17})
    assert not any(a['type']=='peng' for a in env.legal_actions())
    env.assert_invariants()

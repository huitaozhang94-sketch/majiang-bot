import copy
from training import combined_pass_environment as C
from training.confirmed_pass_environment import environment as staged
from tests import test_training_environment as F


def fixture(factory,hand=None):
    hand=hand or [0,0,1,2,3,4,5,6,7,8,9,10,11]
    old=F.BranchTests().fixture([[0],hand,[],[]]);env=factory(2)
    rules=env.rules;env.__dict__.update(copy.deepcopy(old.__dict__));env.rules=rules;env.rules_fingerprint=rules.fingerprint()
    return env


def test_combined_pass_cannot_then_peng_the_same_offer_and_new_draw_unlocks():
    old=fixture(staged);new=fixture(C.environment)
    for env in (old,new):
        env.step({'type':'discard','tile':0});assert env.current_player==1 and env.stage=='hu_response'
        assert env.hands[1].count(0)==2
        env.step({'type':'guo'})
    assert old.stage=='meld_response' and {'type':'peng','tile':0} in old.legal_actions()
    assert new.stage=='discard' and new.current_player==1 and len(new.hands[1])==14
    assert new.passed_win_values[1] is None  # an actual draw occurred, not a peng
    assert new.observe()['state']['response_semantics']==C.RESPONSE_SEMANTICS
    assert '_combined_pass_seats' not in str(new.observe())


def test_pass_bookkeeping_resets_for_a_new_offer_and_new_deal():
    env=fixture(C.environment);env._combined_pass_seats={1}
    assert not env._peng_response_allowed(1,0)
    env._start_responses(0,0)
    assert env._combined_pass_seats==set() and env._peng_response_allowed(1,0)
    env._combined_pass_seats={2};env.reset(3)
    assert env._combined_pass_seats==set()


def test_combined_hu_pass_also_rejects_offered_ming_kong():
    hand=[0,0,0,1,1,2,2,9,9,10,10,11,11]
    old=fixture(staged,hand);new=fixture(C.environment,hand)
    for env in (old,new):
        env.step({'type':'discard','tile':0});assert env.stage=='hu_response'
        env.step({'type':'guo'})
    assert old.stage=='meld_response' and any(a['type']=='gang' for a in old.legal_actions())
    assert new.stage=='discard' and not any(a['type'] in ('peng','gang') and a.get('tile')==0 for a in new.legal_actions())

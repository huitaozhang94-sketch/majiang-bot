"""Target pools must retain real peng alternatives and unready tradeoffs."""
import copy
from collections import Counter
from training.net_environment import NetBloodBattleEnv
from training.net_terminal import restore_kong_liabilities


def physical_root(hand,stage='discard',offered=None):
    env=NetBloodBattleEnv(0);restore_kong_liabilities(env,[],complete=True)
    env.hands=[list(hand),[],[],[]];env.discards=[[],[offered] if offered is not None else [],[],[]]
    env.discard_history=copy.deepcopy(env.discards)
    bag=Counter({t:4 for t in range(27)});bag.subtract(hand)
    if offered is not None:bag.subtract([offered])
    remain=sorted(bag.elements())
    for p in (1,2,3):env.hands[p]=remain[:13];remain=remain[13:]
    env.wall=remain;env.dingque=[2]*4;env.current_player=0;env.stage=stage
    env.drawn=stage=='discard';env.pending=None if offered is None else {'source':1,'tile':offered,'kind':'discard'}
    env.assert_invariants();return env


def test_ming_kong_pool_keeps_peng_and_pass_with_three_concealed_copies():
    from training.full_action_targets import candidate_root
    env=physical_root([4,4,4,0,1,2,8,9,10,11,15,16,17],stage='meld_response',offered=4)
    before=copy.deepcopy(env.hands);root=candidate_root(env)
    assert root['kind']=='meld_response' and root['pool']==env.legal_actions()
    assert {a['type'] for a in root['pool']}=={'peng','gang','guo'}
    peng=copy.deepcopy(env);peng.step({'type':'peng','tile':4})
    assert peng.hands[0].count(4)==1 and len(peng.melds[0][0])==3 and peng.stage=='discard'
    assert env.hands==before and peng.assert_invariants()


def test_discard_targets_retain_unready_choices_rather_than_filtering_to_ready():
    from training.full_action_targets import candidate_root
    env=physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16])
    root=candidate_root(env)
    assert root['kind']=='discard_ev' and root['pool']==env.legal_actions()
    assert {'type':'discard','tile':12} in root['pool'] and {'type':'discard','tile':1} in root['pool']
    assert root['minimum_post_discard_shanten']==0 and root['maximum_post_discard_shanten']>0


def test_own_kong_targets_keep_discards_but_never_decline_offered_selfdraw():
    from training.full_action_targets import candidate_root
    env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17])
    root=candidate_root(env)
    assert root['kind']=='own_kong' and root['pool']==env.legal_actions()
    assert any(a['type']=='gang' and a['kind']=='an' for a in root['pool'])
    winning=physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12,12])
    assert any(a['type']=='zimo' for a in winning.legal_actions())
    assert candidate_root(winning) is None


def test_missing_lack_and_terminal_states_do_not_masquerade_as_clean_discard_roots():
    from training.full_action_targets import candidate_root
    env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,18])
    assert candidate_root(env) is None
    env.terminal=True
    assert candidate_root(env) is None


def test_added_kong_is_compared_with_retaining_the_fourth_copy():
    from training.full_action_targets import candidate_root
    env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17])
    for _ in range(3):env.hands[0].remove(4)
    env.melds[0]=[[4]*3];env.meld_kinds[0]=['peng'];env.assert_invariants()
    root=candidate_root(env)
    assert root['kind']=='own_kong'
    assert {'type':'gang','tile':4,'kind':'bu'} in root['pool']
    assert {'type':'discard','tile':4} in root['pool']
    assert any(a['type']=='discard' and a['tile']!=4 for a in root['pool'])


def test_meld_labels_include_legal_peng_before_missing_suit_is_cleared():
    from training.full_action_targets import candidate_root
    env=physical_root([4,4,4,0,1,2,18,9,10,11,15,16,17],stage='meld_response',offered=4)
    root=candidate_root(env)
    assert root['kind']=='meld_response' and root['pool']==env.legal_actions()
    assert {a['type'] for a in root['pool']}=={'peng','guo'}
    env.step({'type':'peng','tile':4})
    assert env.legal_actions()==[{'type':'discard','tile':18}]
    assert env.assert_invariants()

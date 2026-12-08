import copy
import pytest
from training.net_roots import sample_net_root,compare_actions
from training.real_case_curriculum import RootRejected,public_input_sha
from training.environment import tile


def case(hand,*,own_turn=True,pending=None,source=1,available=None):
    river=[] if pending is None else [tile(pending)]
    return {'case_id':'synthetic','hand_id':'synthetic','split':'test','available':available or ['discard'],
            'observation':{'hand':[tile(t) for t in hand],'melds':[], 'opponent_melds':{},
                'discards':{} if pending is None else {str(source):river},'river':river,
                'my_index':0,'is_my_turn':own_turn,'has_drawn':own_turn,
                'dingque_suit':2,'dingque_suits':[2,2,2,2], 'remaining_tiles':108-len(hand)-39-len(river),
                'won_players':[],'pending_tile':tile(pending) if pending is not None else None,
                'pending_source':source if pending is not None else None}}


def test_unready_discard_world_preserves_all_tiles_and_ignores_private_injection():
    c=case([0,0,1,2,4,5,7,9,10,12,13,15,16,17])
    a,h,m=sample_net_root(c,301)
    injected=copy.deepcopy(c);injected['observation'].update(hidden_hands=[[3]*13]*4,future_wall=[8]*55)
    b,_,_=sample_net_root(injected,301)
    assert a.hands==b.hands and a.wall==b.wall and a.assert_invariants()
    assert m['historical_kong_liabilities_verified'] and not a.kong_payments


def test_ming_response_exposes_peng_gang_guo_without_fabricating_a_hu_menu():
    c=case([0,0,0,1,2,4,5,7,9,10,12,13,15],own_turn=False,pending=0,available=['peng','gang','guo'])
    env,_,_=sample_net_root(c,301)
    assert {a['type'] for a in env.legal_actions()}=={'peng','gang','guo'}
    assert env.stage=='meld_response' and env.assert_invariants()


def test_missing_meld_provenance_is_not_silently_treated_as_zero_kong_history():
    c=case([0,0,0,1,2,4,5,7,9,10,12,13,15,16]);c['observation']['melds']=[{'type':'gang','tiles':[tile(8)]*4}]
    with pytest.raises(RootRejected):sample_net_root(c,301)


def test_terminal_comparison_rejects_truncation_and_compares_every_legal_action():
    c=case([0,0,1,2,4,5,7,9,10,12,13,15,16,17])
    result=compare_actions(c,world_seeds=[301],max_steps=1)
    assert not result['valid'] and result['rejections']
    assert result['production_recommendation'] is None


def test_winner_inventory_needs_public_win_kind_and_preserves_selfdraw_14():
    c=case([0,0,1,2,4,5,7,9,10,12,13,15,16,17])
    c['observation']['won_players']=[3];c['observation']['remaining_tiles']-=1
    with pytest.raises(RootRejected,match='winner_inventory'):sample_net_root(c,301)
    evidence={'public_sha256':public_input_sha(c,include_verification=True),'kinds':{'3':'zimo'}}
    env,_,_=sample_net_root(c,301,winner_inventory=evidence)
    assert len(env.hands[3])==14 and env.assert_invariants()


def test_fully_terminal_branches_use_common_world_and_conserve_future_ledger():
    from training.policy import baseline_action
    c=case([0,0,1,2,4,5,7,9,10,12,13,15,16,17])
    result=compare_actions(c,world_seeds=[301,302],policy=baseline_action)
    assert result['valid'] and len(result['estimates'])==len(set([0,0,1,2,4,5,7,9,10,12,13,15,16,17]))
    for row in result['samples']:
        assert len(row['results'])==len(result['all_root_actions_compared'])
        for b in row['results']:
            assert b['ledger_conserved'] and sum(b['all_seat_scores'])==0
            assert b['historical_kong_liabilities_verified']


def test_own_concealed_and_added_kong_are_in_the_uniform_root_menu():
    c=case([0,0,0,0,1,2,4,5,7,9,10,12,13,15])
    env,_,_=sample_net_root(c,301)
    assert {'type':'gang','tile':0,'kind':'an'} in env.legal_actions()
    c=case([0,1,2,4,5,7,9,10,12,13,15])
    c['observation']['melds']=[{'type':'peng','tiles':[tile(0)]*3,'from_who':1}]
    c['observation']['discards']={'1':[tile(0)]};c['observation']['remaining_tiles']=55
    env,_,_=sample_net_root(c,301)
    assert {'type':'gang','tile':0,'kind':'bu'} in env.legal_actions()


def test_other_players_ron_preempts_the_hero_peng_or_kong_choice():
    from training.net_environment import NetBloodBattleEnv
    from training.net_roots import _branch
    from training.net_terminal import restore_kong_liabilities
    from training.policy import baseline_action
    from training.fast_shanten import offline_acceleration
    from collections import Counter
    env=NetBloodBattleEnv(301)
    env.hands[0]=[0,0,0,4,5,7,9,10,12,13,15,16,17]
    env.hands[2]=[1,2,6,6,6,9,9,9,15,15,15,17,17]
    fixed=Counter(env.hands[0]+env.hands[2]+[0])
    free=[t for t in range(27) for _ in range(4-fixed[t])]
    env.hands[1]=free[:13];env.hands[3]=free[13:26];env.wall=free[26:]
    env.discards=[[],[0],[],[]];env.discard_history=copy.deepcopy(env.discards)
    env.dingque=[2]*4;env.stage='meld_response';env.current_player=0;env.drawn=False
    env.pending={'source':1,'tile':0,'kind':'discard'};env.responses=[]
    restore_kong_liabilities(env,[],complete=True)
    assert env._ron_allowed(2,0) and env.assert_invariants()
    with offline_acceleration():
        result=_branch(env,0,{'type':'peng','tile':0},baseline_action,2000)
    assert result['call_cancelled_by_ron'] and result['ledger_conserved']

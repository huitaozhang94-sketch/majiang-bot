import copy
from test_full_action_targets import physical_root


def test_ron_offer_keeps_hu_and_guo_without_using_future_wall_order():
    from training.independent_targets import candidate_root,phase_key
    env=physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12],stage='hu_response',offered=12)
    a=candidate_root(env)
    assert a=={'kind':'ron_offer','pool':[{'type':'hu'},{'type':'guo'}]}
    altered=copy.deepcopy(env);altered.wall.reverse()
    assert candidate_root(altered)==a
    assert phase_key(a['kind'],17)==('ron_offer','late')


def test_independent_scope_retains_peng_kong_pass_and_does_not_decline_selfdraw():
    from training.independent_targets import candidate_root
    env=physical_root([4,4,4,0,1,2,8,9,10,11,15,16,17],stage='meld_response',offered=4)
    assert {a['type'] for a in candidate_root(env)['pool']}=={'peng','gang','guo'}
    env=physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12,12])
    assert any(a['type']=='zimo' for a in env.legal_actions()) and candidate_root(env) is None

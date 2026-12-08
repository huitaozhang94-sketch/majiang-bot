"""Public candidate projections must match physical claim/discard semantics."""
import copy
import pytest
from training.payout_labels import public_observation
from test_full_action_targets import physical_root


def codes(state):return [t['suit']*9+t['rank']-1 for t in state['hand']]


def test_peng_projection_includes_legal_discard_cost_and_preserves_inventory():
    from training.action_successors import project
    env=physical_root([4,4,4,0,1,2,18,9,10,11,15,16,17],stage='meld_response',offered=4)
    obs=public_observation(env);before=copy.deepcopy(obs)
    result=project(obs,{'type':'peng','tile':4})
    assert len(result['branches'])==1 and result['branches'][0]['followup_discard']==18
    after=result['branches'][0]['state']
    expected=copy.deepcopy(env);expected.step({'type':'peng','tile':4});expected.step({'type':'discard','tile':18})
    assert sorted(codes(after))==sorted(expected.hands[0]) and codes(after).count(4)==1
    assert len(after['melds'])==1 and len(after['melds'][0]['tiles'])==3
    assert result['inventory_preserved'] is True and obs==before


@pytest.mark.parametrize('kind',['an','bu','ming'])
def test_kong_projection_has_no_invented_replacement_tile(kind):
    from training.action_successors import project
    if kind=='ming':
        env=physical_root([4,4,4,0,1,2,8,9,10,11,15,16,17],stage='meld_response',offered=4)
    else:
        env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17])
        if kind=='bu':
            for _ in range(3):env.hands[0].remove(4)
            env.melds[0]=[[4]*3];env.meld_kinds[0]=['peng']
    obs=public_observation(env);result=project(obs,{'type':'gang','tile':4,'kind':kind})
    assert result['replacement_draw_not_sampled'] is True
    assert result['conditional_on_no_rob_kong'] is (kind=='bu')
    assert len(result['branches'])==1
    after=result['branches'][0]['state'];mk=len(after['melds'])
    assert len(codes(after))+3*mk==13 and codes(after).count(4)==0
    assert len(after['melds'][0]['tiles'])==4 and after['melds'][0]['kind']==kind
    assert after['melds'][0]['from_who']==(0 if kind=='an' else 1 if kind=='ming' else None)
    assert result['inventory_preserved'] is True


def test_private_simulator_quote_is_ignored_and_hidden_inputs_rejected():
    from training.action_successors import project
    env=physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16]);obs=public_observation(env)
    a={'type':'discard','tile':1};original=project(obs,a)
    obs['state']['win_offer']={'total_income':12345}
    assert project(obs,a)==original
    obs['state']['wall']=[1,2]
    with pytest.raises(ValueError,match='non-public'):project(obs,a)


def test_projection_refuses_unoffered_or_physically_impossible_claims():
    from training.action_successors import project
    env=physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16]);obs=public_observation(env)
    for action in [{'type':'gang','tile':1,'kind':'an'},{'type':'peng','tile':1},{'type':'discard','tile':20}]:
        with pytest.raises(ValueError):project(obs,action)

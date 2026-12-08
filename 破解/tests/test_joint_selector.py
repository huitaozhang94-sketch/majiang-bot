import hashlib
import json
import pytest
from training.payout_labels import public_observation
from test_full_action_targets import physical_root


def scene(ron=False):
    env=physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12],stage='hu_response',offered=12) if ron else physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16])
    obs=public_observation(env)
    model={'context':{'room':obs['room'],'passed_win_rule':obs['state']['passed_win_rule'],
        'options_sha256':hashlib.sha256(json.dumps(obs['state']['room_options'],sort_keys=True,separators=(',',':')).encode()).hexdigest()}}
    return obs,env.legal_actions(),model


def test_zero_selector_is_exact_baseline_without_feature_extraction(monkeypatch):
    from training import joint_selector as S
    monkeypatch.setattr(S.F,'features',lambda *a:pytest.fail('zero must bypass features'))
    baseline={'type':'discard','tile':4}
    assert S.JointResearchSelector({},enabled=True).select({},[],baseline)['action'] is baseline


def test_public_pool_rejects_dropped_legal_discard():
    from training.joint_selector import public_pool
    obs,legal,_=scene()
    assert public_pool(obs,legal)==legal
    with pytest.raises(ValueError,match='complete'):public_pool(obs,legal[1:])


@pytest.mark.parametrize('kind',['an','bu','ming'])
def test_public_pool_preserves_all_kong_and_non_kong_alternatives(kind):
    from training.joint_selector import public_pool
    if kind=='ming':env=physical_root([4,4,4,0,1,2,8,9,10,11,15,16,17],stage='meld_response',offered=4)
    else:
        env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17])
        if kind=='bu':
            for _ in range(3):env.hands[0].remove(4)
            env.melds[0]=[[4]*3];env.meld_kinds[0]=['peng']
    obs=public_observation(env);legal=env.legal_actions()
    assert public_pool(obs,legal)==legal
    if kind=='ming':
        with pytest.raises(ValueError):public_pool(obs,[a for a in legal if a['type']!='gang'])


def test_ron_never_executes_without_explicit_offline_manual_simulation():
    from training.joint_selector import JointResearchSelector
    obs,legal,model=scene(True)
    result=JointResearchSelector(model,1.,enabled=True).select(obs,legal,legal[0],manual_plan={'mode':'auto'})
    assert result['action'] is None and result['requires_manual_confirmation'] is True


def test_human_plan_and_any_failed_candidate_preserve_original_action(monkeypatch):
    from training import joint_selector as S
    obs,legal,model=scene();baseline=legal[0];selector=S.JointResearchSelector(model,1.,enabled=True)
    assert selector.select(obs,legal,baseline,manual_plan={'mode':'seven_pairs'})['action'] is baseline
    def fail(*a):raise ValueError('unsupported candidate')
    monkeypatch.setattr(S.F,'features',fail)
    result=selector.select(obs,legal,baseline,manual_plan={'mode':'auto'})
    assert result['action'] is baseline and result['status']=='whole_pool_fallback'


def grant_exchange(selector):
    from training.net_environment import NetBloodBattleEnv
    env=NetBloodBattleEnv(0);obs=public_observation(env);legal=env.legal_actions()
    selector.select(obs,legal,legal[0],manual_plan={'mode':'auto'})


def test_manual_advice_keeps_both_legal_choices_without_executing_one(monkeypatch):
    from training import joint_selector as S
    obs,legal,model=scene(True);selector=S.JointResearchSelector(model,1.,enabled=True)
    grant_exchange(selector)
    monkeypatch.setattr(S.R,'predict_pool',lambda model,vectors,baseline_index:[0.,2.])
    result=selector.select(obs,legal,legal[0],manual_plan={'mode':'auto'})
    assert result['action'] is None and result['preferred_action']=={'type':'guo'}
    assert result['pool']==legal and result['requires_manual_confirmation'] is True


def test_offline_pass_limit_and_reconnect_history_do_not_grant_new_passes(monkeypatch):
    from training import joint_selector as S
    obs,legal,model=scene(True);selector=S.JointResearchSelector(model,1.,enabled=True,simulate_manual_choices=True)
    grant_exchange(selector)
    monkeypatch.setattr(S.R,'predict_pool',lambda model,vectors,baseline_index:[0.,2.])
    assert selector.select(obs,legal,legal[0],manual_plan={'mode':'auto'})['action']=={'type':'guo'}
    assert selector.select(obs,legal,legal[0],manual_plan={'mode':'auto'})['action'] is legal[0]
    selector.reset_history()
    assert selector.select(obs,legal,legal[0],manual_plan={'mode':'auto'})['action'] is legal[0]

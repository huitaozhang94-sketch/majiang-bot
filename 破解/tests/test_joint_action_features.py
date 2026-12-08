import copy
import pytest
from training.payout_labels import public_observation
from test_full_action_targets import physical_root


def test_joint_public_encoder_keeps_ron_and_nonwin_inputs_in_separate_blocks():
    from training import joint_action_features as J
    normal=public_observation(physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16]))
    ron=public_observation(physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12],stage='hu_response',offered=12))
    before=copy.deepcopy(ron)
    a=J.features(normal,{'type':'discard','tile':1});b=J.features(ron,{'type':'hu'});c=J.features(ron,{'type':'guo'})
    assert a[:3]==[1.,1.,0.] and b[:3]==c[:3]==[1.,0.,1.]
    assert all(v==0 for v in a[J.RON_START:])
    assert all(v==0 for v in b[3:J.RON_START])
    assert b!=c and ron==before
    J.inputs([a,b,c])


def test_joint_encoding_never_uses_simulator_quote_or_hidden_wall():
    from training import joint_action_features as J
    obs=public_observation(physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12],stage='hu_response',offered=12))
    a=J.features(obs,{'type':'hu'});obs['state']['win_offer']={'total_income':9999}
    assert J.features(obs,{'type':'hu'})==a
    obs['state']['wall']=[1]
    with pytest.raises(ValueError,match='non-public'):J.features(obs,{'type':'hu'})


def test_joint_schema_rejects_cross_scope_nonzero_features_and_missing_scope():
    from training import joint_action_features as J
    obs=public_observation(physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16]))
    x=J.features(obs,{'type':'discard','tile':1});x[J.RON_START]=1.
    with pytest.raises(ValueError):J.inputs([x])
    x=J.features(obs,{'type':'discard','tile':1});x[1:3]=[0.,0.]
    with pytest.raises(ValueError):J.inputs([x])

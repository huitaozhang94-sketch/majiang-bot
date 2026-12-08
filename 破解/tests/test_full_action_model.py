"""Missing alternatives and sunk score offsets cannot corrupt action values."""
import copy
import pytest
from training.full_action_features import FEATURE_NAMES
from training.terminal_targets import LABEL


def rows():
    from training.full_action_model import pool_digest
    pool=[{'type':'discard','tile':0},{'type':'discard','tile':1}];digest=pool_digest(pool);out=[]
    for hand in range(8):
        for a in range(2):
            x=[1.]+[0.]*(len(FEATURE_NAMES)-1);x[FEATURE_NAMES.index('shape_mean_shanten_div6')]=a*.5
            out.append({'hand_id':str(hand),'root_id':str(hand),'kind':'discard_ev','action':pool[a],
                'pool_size':2,'pool_sha256':digest,'baseline':a==1,'x':x,'y':hand*20-a*10,
                'hu_after_root':1,'dealin_after_root':0,'label_semantics':LABEL})
    return out


def test_return_model_learns_preferences_and_ignores_root_cash_offsets():
    from training import full_action_model as M
    data=rows();before=copy.deepcopy(data);a=M.fit(data,l2=1.)
    shifted=copy.deepcopy(data)
    for r in shifted:r['y']+=1000+int(r['hand_id'])
    b=M.fit(shifted,l2=1.)
    x=[r['x'] for r in data[:2]];scores=M.predict_pool(a,x)
    assert scores[0]>scores[1] and sum(scores)==pytest.approx(0)
    assert M.predict_pool(b,x)==pytest.approx(scores) and data==before
    assert a['production_enabled'] is False


def test_missing_pool_candidate_or_pool_hash_is_rejected():
    from training import full_action_model as M
    data=rows()
    with pytest.raises(ValueError,match='pool'):M.fit(data[1:])
    data[0]['pool_sha256']='0'*64
    with pytest.raises(ValueError,match='pool'):M.fit(data)


def test_meld_pool_cannot_omit_guo_or_disguise_own_kong_as_meld_claim():
    from training import full_action_model as M
    data=rows()
    for r in data:r['kind']='meld_response'
    with pytest.raises(ValueError):M.fit(data)


def test_model_metrics_preserve_baseline_on_ties_and_reject_nonfinite_weights():
    from training import full_action_model as M
    data=rows()
    for r in data:r['y']=0
    model=M.fit(data);m=M.metrics(data,model)
    assert m['changed_root_fraction']==0 and m['one_action_then_frozen_policy_root_delta']==0
    model['weights'][0]=float('nan')
    with pytest.raises(ValueError):M.predict_pool(model,[r['x'] for r in data[:2]])

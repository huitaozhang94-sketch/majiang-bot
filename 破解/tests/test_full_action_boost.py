"""A nonlinear learner must descend the actual root-centered loss."""
import copy
import pytest
from test_full_action_model import rows


def test_boosting_descends_centered_loss_and_preserves_cash_offset_invariance():
    from training import full_action_boost as B
    data=rows();before=copy.deepcopy(data)
    model=B.fit(data,max_depth=2,rounds=10,min_leaf=2,leaf_l2=1.)
    losses=model['training_loss']
    assert len(losses)>1 and all(b<a for a,b in zip(losses,losses[1:]))
    x=[r['x'] for r in data[:2]];score=B.predict_pool(model,x)
    assert score[0]>score[1] and sum(score)==pytest.approx(0)
    shifted=copy.deepcopy(data)
    for r in shifted:r['y']+=1000+int(r['hand_id'])
    other=B.fit(shifted,max_depth=2,rounds=10,min_leaf=2,leaf_l2=1.)
    assert B.predict_pool(other,x)==pytest.approx(score) and data==before
    assert model['production_enabled'] is False


def test_boosting_keeps_zero_signal_exactly_zero_and_preserves_baseline_ties():
    from training import full_action_boost as B
    data=rows()
    for r in data:r['y']=0
    model=B.fit(data,min_leaf=2)
    assert not model['trees']
    assert B.metrics(data,model)['changed_root_fraction']==0


def test_invalid_tree_cannot_be_used_for_inference():
    from training import full_action_boost as B
    data=rows();model=B.fit(data,min_leaf=2,leaf_l2=1.)
    model['trees'][0]['scale']=float('nan')
    with pytest.raises(ValueError):B.predict_pool(model,[r['x'] for r in data[:2]])

import copy
import pytest
from test_full_action_model import rows


def test_model_preserves_baseline_zero_and_predicts_real_paired_improvement():
    from training import baseline_residual as R
    data=rows();before=copy.deepcopy(data);model=R.fit(data,l2=1.)
    scores=R.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=1)
    assert scores[1]==0 and scores[0]>0 and data==before
    shifted=copy.deepcopy(data)
    for r in shifted:r['y']+=1000+int(r['hand_id'])
    other=R.fit(shifted,l2=1.)
    assert R.predict_pool(other,[r['x'] for r in data[:2]],baseline_index=1)==pytest.approx(scores)
    assert model['production_enabled'] is False


def test_negative_native_relative_prior_does_not_change_actions_on_tiny_scores():
    from training import baseline_residual as R
    data=rows()
    for r in data:
        r['x']=[1.]+[0.]*(len(r['x'])-1)
        r['y']=10. if r['baseline'] else 0.
    model=R.fit(data,l2=100.)
    score=R.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=1)
    assert score==pytest.approx([-10.,0.])
    assert R.metrics(data,model)['changed_root_fraction']==0


def test_residual_features_use_only_public_vectors_and_known_baseline_index():
    from training import baseline_residual as R
    data=rows();vectors=[r['x'] for r in data[:2]];a=R.public_vectors(vectors,1)
    for r in data:r['y']=-99999
    assert R.public_vectors(vectors,1).tolist()==a.tolist()
    with pytest.raises(ValueError):R.public_vectors(vectors,True)
    with pytest.raises(ValueError):R.public_vectors(vectors,2)


def test_residual_model_rejects_incomplete_action_pool_and_nonfinite_weights():
    from training import baseline_residual as R
    data=rows()
    with pytest.raises(ValueError):R.fit(data[1:])
    model=R.fit(data);model['weights'][0]=float('nan')
    with pytest.raises(ValueError):R.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=1)

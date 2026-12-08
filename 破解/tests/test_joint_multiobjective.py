import copy
import numpy as np
import pytest
from test_joint_baseline_residual import samples


def event_rows():
    rows=samples()
    for i,row in enumerate(rows):
        row['hu_after_root']=int(row['baseline'] or i%2==0)
        row['dealin_after_root']=int(not row['baseline'] and i%3==0)
    return rows


def test_three_heads_keep_native_zero_and_cash_matches_original_estimator():
    from training import joint_multiobjective as M,joint_baseline_residual as R
    rows=event_rows();model=M.fit(rows,l2=10.);old=R.fit(rows,l2=10.);*_,groups=R.arrays(rows)
    shifted=copy.deepcopy(rows)
    for row in shifted:row['y']+=1000 if row['root_id']=='r' else -2000
    other=M.fit(shifted,l2=10.)
    for idx in groups.values():
        vectors=[rows[i]['x'] for i in idx];base=next(j for j,i in enumerate(idx) if rows[i]['baseline'])
        a=M.predict_pool(model,vectors,baseline_index=base);b=M.predict_pool(other,vectors,baseline_index=base)
        assert np.asarray(a)[:,base].tolist()==[0.,0.,0.]
        assert np.asarray(a)==pytest.approx(np.asarray(b))
        assert a[0]==pytest.approx(R.predict_pool(old,vectors,baseline_index=base))
    assert model['production_enabled'] is False


def test_utility_can_keep_baseline_when_extra_cash_costs_hu_and_dealin():
    from training import joint_multiobjective as M
    heads=[[0.,5.],[0.,-.5],[0.,.2]]
    assert M.utility(heads,hu_value=0.,fire_value=0.)==[0.,5.]
    assert np.argmax(M.utility(heads,hu_value=8.,fire_value=16.))==0
    for hu,fire in [(-1,1),(1,-1),(True,1),(1,float('nan'))]:
        with pytest.raises(ValueError):M.utility(heads,hu_value=hu,fire_value=fire)


def test_signed_event_heads_are_not_reported_as_calibrated_probabilities():
    from training import joint_multiobjective as M
    model=M.fit(event_rows(),l2=10.)
    assert model['event_scores_are_calibrated_probabilities'] is False
    model['weights'][0][0]=float('nan')
    with pytest.raises(ValueError):M.predict_pool(model,[event_rows()[0]['x'],event_rows()[1]['x']],baseline_index=0)

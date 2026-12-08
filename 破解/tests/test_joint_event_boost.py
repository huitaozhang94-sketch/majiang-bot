import copy
import numpy as np
import pytest
from test_joint_multiobjective import event_rows


def test_paired_gradient_includes_the_native_anchor():
    from training import joint_event_boost as B,joint_multiobjective as M
    rows=event_rows();_,_,w,groups,_=M.R.paired_arrays(rows)
    residual=M.targets(rows,groups)[:,1];pseudo,curvature=B.pseudo(residual,w,groups,rows)
    direction=np.random.default_rng(8).normal(size=len(rows));anchored=B.anchor(direction,groups,rows)
    expected=float((w*residual)@anchored)
    assert float((curvature*pseudo)@direction)==pytest.approx(expected)
    eps=1e-6
    plus=float(w@((residual-eps*anchored)**2));minus=float(w@((residual+eps*anchored)**2))
    assert (plus-minus)/(2*eps)==pytest.approx(-2*expected,rel=1e-6,abs=1e-8)


def test_event_boost_descends_actual_paired_loss_and_preserves_cash_shift():
    from training import joint_event_boost as B,joint_multiobjective as M
    rows=event_rows();model=B.fit(rows,max_depth=2,rounds=8,min_leaf=2,leaf_l2=1.)
    assert any(len(h['training_loss'])>1 for h in model['events'])
    assert all(all(b<a for a,b in zip(h['training_loss'],h['training_loss'][1:])) for h in model['events'])
    shifted=copy.deepcopy(rows)
    for r in shifted:r['y']+=1000 if r['root_id']=='r' else -2000
    other=B.fit(shifted,max_depth=2,rounds=8,min_leaf=2,leaf_l2=1.)
    *_,groups=M.R.arrays(rows)
    for idx in groups.values():
        vectors=[rows[i]['x'] for i in idx];base=next(j for j,i in enumerate(idx) if rows[i]['baseline'])
        a=B.predict_pool(model,vectors,baseline_index=base);b=B.predict_pool(other,vectors,baseline_index=base)
        assert np.asarray(a)[:,base].tolist()==[0.,0.,0.]
        assert np.asarray(a)==pytest.approx(np.asarray(b))


def test_zero_event_labels_stay_zero_and_invalid_tree_rejects():
    from training import joint_event_boost as B
    rows=event_rows()
    for r in rows:r['hu_after_root']=1;r['dealin_after_root']=0
    model=B.fit(rows,rounds=5,min_leaf=2)
    assert all(not head['trees'] for head in model['events'])
    model['events'][0]['trees']=[{'scale':1.,'tree':{'value':float('nan')}}]
    with pytest.raises(ValueError):B.predict_pool(model,[rows[0]['x'],rows[1]['x']],baseline_index=0)

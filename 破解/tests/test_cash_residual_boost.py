import numpy as np
import pytest
from training import cash_residual_boost as C


def test_residual_fit_is_anchored_and_reduces_actual_paired_cash_loss():
    x=np.asarray([[0.],[1.],[0.],[2.]]);groups={('a','r'):[0,1],('b','r'):[2,3]}
    rows=[{'baseline':True},{'baseline':False}]*2
    y=np.asarray([0.,10.,0.,20.]);w=np.asarray([0.,1.,0.,1.])
    head=C.fit_head(x,y,w,groups,rows,max_depth=2,rounds=12,learning_rate=.5,min_leaf=2,leaf_l2=1.)
    raw=C.tree_raw(head,x,max_depth=2);pred=C.B.anchor(raw,groups,rows)
    assert pred[0]==pred[2]==0
    assert head['training_loss'][-1]<head['training_loss'][0]
    assert all(b<a for a,b in zip(head['training_loss'],head['training_loss'][1:]))
    assert np.average((y-pred)**2,weights=w)<np.average(y*y,weights=w)


def test_zero_residual_does_not_manufacture_a_cash_change():
    x=np.asarray([[0.],[1.]]);g={('a','r'):[0,1]};rows=[{'baseline':True},{'baseline':False}]
    head=C.fit_head(x,np.zeros(2),np.asarray([0.,1.]),g,rows,max_depth=2,rounds=4,learning_rate=.1,min_leaf=2,leaf_l2=20.)
    assert head['trees']==[]
    assert np.array_equal(C.tree_raw(head,x,max_depth=2),np.zeros(2))


def test_nonfinite_cash_tree_is_rejected():
    with pytest.raises(ValueError):
        C.tree_raw({'trees':[{'scale':.1,'tree':{'value':float('nan')}}]},np.zeros((2,1)),max_depth=2)

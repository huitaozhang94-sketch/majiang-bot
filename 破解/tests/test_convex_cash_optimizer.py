import importlib
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest


def optimizer():
    assert importlib.util.find_spec('training.convex_cash_optimizer') is not None,'roundoff-certified convex optimizer is missing'
    return importlib.import_module('training.convex_cash_optimizer')


def failed_training_fold():
    from training import compact_cash_ranking as C,incumbent_cash_ranking as R
    folder=Path('diagnostics/20261118-incumbent-iteration')
    spec=importlib.util.spec_from_file_location('optimizer_regression_folds','diagnostics/20261118-evening-action-unit/fit_models.py')
    F=importlib.util.module_from_spec(spec);spec.loader.exec_module(F)
    plan=json.loads((folder/'protocol.json').read_text(encoding='utf8'))
    folds=F.hand_folds([str(s) for s in plan['phases']['train']]);rows=[]
    for seed in plan['phases']['train']:
        if folds[str(seed)]!=0:rows.extend(json.loads((folder/'games'/f'{seed}.json').read_text(encoding='utf8'))['rows'])
    x,p,n,w,_=R.pair_arrays(rows,plan['reference_model_sha256'])
    return x[:,C.INDICES],p,n,w


def test_roundoff_stall_is_reproduced_and_repaired_with_small_optimum_error_bound():
    O=optimizer()
    from training import incumbent_cash_ranking as R
    x,p,n,w=failed_training_fold()
    with pytest.raises(ValueError,match='did not converge'):R.solve(x,p,n,w,3.)
    weights,status=O.solve(x,p,n,w,3.)
    loss,g,h=R.loss_derivatives(weights,x,p,n,w,3.)
    assert status['converged'] is True
    assert np.linalg.norm(g)/3<=1e-6
    assert status['strong_convexity_weight_error_bound']==pytest.approx(float(np.linalg.norm(g)/3))
    assert loss<R.loss_derivatives(np.zeros(x.shape[1]),x,p,n,w,3.)[0]


def test_zero_cost_problem_converges_at_exact_zero_and_invalid_regularization_rejected():
    O=optimizer();x=np.eye(3);z=np.zeros(3);w=np.ones(3)
    weights,status=O.solve(x,z,z,w,3.)
    assert weights.tolist()==[0,0,0] and status['converged']
    for l2 in (0,-1,float('nan')):
        with pytest.raises(ValueError):O.solve(x,z,z,w,l2)

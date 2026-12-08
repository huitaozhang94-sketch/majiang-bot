import copy
import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture


def auditor():
    path=Path(__file__).parents[1]/'diagnostics/20261118-incumbent-iteration/audit_fit.py'
    spec=importlib.util.spec_from_file_location('incumbent_fitting_audit_test',path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def test_fit_audit_recomputes_weights_and_checks_whole_hand_membership():
    A=auditor();I,rows,text,digest,_,_=fixture()
    parameters=dict(reference_json=text,reference_sha256=digest,l2=30)
    provenance=dict(mode='pilot',test_only=True)
    hands=sorted(set(r['hand_id'] for r in rows))
    model=I.fit(rows,**parameters)
    model.update(training_hand_ids=hands,training_provenance=provenance,fitting_mode='pilot',fold=0)
    assert A.verify_model(model,rows,parameters,hands,provenance,fold=0)
    bad=copy.deepcopy(model);bad['weights'][0]+=.5
    with pytest.raises(ValueError):A.verify_model(bad,rows,parameters,hands,provenance,fold=0)
    bad=copy.deepcopy(model);bad['training_hand_ids'].append('validation-hand')
    with pytest.raises(ValueError):A.verify_model(bad,rows,parameters,hands,provenance,fold=0)

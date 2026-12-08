import copy

import pytest

from test_incumbent_cash_improvement import fixture


def test_roundoff_revision_preserves_features_labels_and_reference_contract():
    from training import compact_cash_ranking as old,compact_cash_ranking_v2 as C
    _,data,text,digest,_,_=fixture();before=copy.deepcopy(data)
    assert C.PUBLIC_NAMES==old.PUBLIC_NAMES and C.PROJECTION==old.PROJECTION and C.KIND==old.KIND
    parameters=dict(reference_json=text,reference_sha256=digest,l2=3)
    original=old.fit(data,**parameters);repaired=C.fit(data,**parameters)
    assert repaired['weights']==pytest.approx(original['weights'],abs=1e-6)
    assert data==before and repaired['optimizer']['converged']
    assert repaired['optimizer']['strong_convexity_weight_error_bound']<=1e-6
    old.validate(repaired);C.validate(repaired)

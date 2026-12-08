import copy
import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture


def fitter():
    path=Path('diagnostics/20261118-endgame-curriculum/fit_models.py')
    assert path.exists(),'combined endgame fitting is missing'
    spec=importlib.util.spec_from_file_location('endgame_fit_unit',path)
    M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M);return M


def test_merge_deduplicates_entire_roots_and_rejects_conflicting_returns():
    F=fitter();_,data,_,digest,_,_=fixture()
    merged=F.merge_rows(data,data[:2],digest)
    assert len(merged)==len(data)
    bad=copy.deepcopy(data[:2]);bad[0]['world_cash'][0]+=1
    with pytest.raises(ValueError):F.merge_rows(data,bad,digest)


def test_kong_training_roots_are_excluded_as_complete_groups_by_scope():
    F=fitter();_,data,_,digest,_,_=fixture()
    from training.full_action_model import pool_digest
    extra=copy.deepcopy(data[:2]);extra[0]['action']=dict(type='gang',tile=0,kind='an')
    pool=[r['action'] for r in extra]
    for row in extra:row.update(root_id='kong-only-test',kind='own_kong',legal_actions=pool,pool_sha256=pool_digest(pool))
    assert F.merge_rows(data+extra,[],digest)==data

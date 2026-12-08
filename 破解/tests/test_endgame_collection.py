import copy
import importlib.util
from pathlib import Path

import pytest

from test_incumbent_cash_improvement import fixture


def collector():
    path=Path('diagnostics/20261118-endgame-curriculum/collect.py')
    assert path.exists(),'complete terminal endgame collection is missing'
    spec=importlib.util.spec_from_file_location('endgame_collect_test',path)
    M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
    return M


def test_rows_preserve_all_actions_three_paired_worlds_and_exact_reference():
    C=collector();I,data,_,digest,legal,_=fixture()
    root=dict(root_id='0-tail',legal_actions=legal,baseline_action=legal[0])
    hand=dict(seed=0,split='train')
    packets=[dict(wall_index=i,world_id=hex(i+1)[2:].zfill(64),results=[
        dict(future_net=i+8*j,terminal_complete=True,ledger_conserved=True) for j in range(2)]) for i in range(3)]
    before=copy.deepcopy(packets)
    rows=C.make_rows(hand,root,packets,[r['x'] for r in data[:2]],digest)
    _,targets,_,groups=I.validate_rows(rows,digest)
    assert len(groups)==1 and targets.tolist()==[0,8]
    assert rows[1]['world_cash']==[8,9,10] and rows[1]['world_ids']==[p['world_id'] for p in packets]
    assert packets==before
    for incomplete in [packets[:2],[dict(p,results=p['results'][:1]) for p in packets]]:
        with pytest.raises(ValueError):C.make_rows(hand,root,incomplete,[r['x'] for r in data[:2]],digest)


def test_original_world_is_unshuffled_and_new_wall_seeds_are_distinct():
    C=collector()
    assert C.wall_seed('909001-70',0) is None
    assert C.wall_seed('909001-70',1)!=C.wall_seed('909001-70',2)
    assert C.wall_seed('909002-70',1)!=C.wall_seed('909001-70',1)
    with pytest.raises(ValueError):C.wall_seed('909001-70',3)

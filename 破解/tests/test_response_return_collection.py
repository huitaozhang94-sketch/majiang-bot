import importlib.util
from pathlib import Path

import pytest


def collector():
    p=Path('diagnostics/20261118-response-curriculum/collect.py')
    assert p.exists(),'full-terminal joint response collection is missing'
    s=importlib.util.spec_from_file_location('response_return_test',p)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m


def test_all_joint_choices_use_same_complete_future_worlds():
    M=collector();pool=[dict(type='hu'),dict(type='peng',tile=5),dict(type='guo')]
    root=dict(root_id='909000-5',kind='joint_win_meld',legal_actions=pool,baseline_action=pool[0],public_sha256='public')
    packets=[dict(wall_index=i,world_id=str(i),results=[dict(terminal_complete=True,ledger_conserved=True,future_net=i+j) for j in range(3)]) for i in range(3)]
    rows=M.make_rows(dict(seed=909000,split='train'),root,packets)
    assert len(rows)==3 and [r['action'] for r in rows]==pool
    assert [r['world_cash'] for r in rows]==[[0,1,2],[1,2,3],[2,3,4]]
    assert all(r['world_ids']==['0','1','2'] for r in rows)
    packets[1]['results'][2]['terminal_complete']=False
    with pytest.raises(ValueError):M.make_rows(dict(seed=909000,split='train'),root,packets)

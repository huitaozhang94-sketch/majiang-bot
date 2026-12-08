import copy
import importlib.util
from pathlib import Path

import pytest


def probe():
    path=Path('diagnostics/20261118-incumbent-ranking/probe_variance.py')
    assert path.exists(),'source-bound wall variance probe is missing'
    spec=importlib.util.spec_from_file_location('variance_probe_test',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_root_selection_is_fixed_training_prefix_and_never_uses_outcomes():
    P=probe()
    records=[dict(seed=i,split='train',roots=[dict(root_id=f'{i}-{j}',step=j) for j in range(3)]) for i in range(3)]
    before=copy.deepcopy(records)
    selected=P.select_roots(records,limit=8)
    assert [(r['seed'],root['root_id']) for r,root in selected]==[(i,f'{i}-{j}') for i in range(3) for j in range(3)][:8]
    assert records==before
    with pytest.raises(ValueError):P.select_roots([dict(records[0],split='heldout')],limit=1)


def test_more_wall_seeds_are_distinct_and_preserve_all_current_information():
    P=probe()
    from training.net_environment import NetBloodBattleEnv
    from training.terminal_targets import root_digest
    from training.payout_labels import public_observation
    env=NetBloodBattleEnv(47);identity=root_digest(env)
    seeds=[P.wall_seed('root-a',i) for i in range(32)]
    assert len(set(seeds))==32 and P.wall_seed('root-b',0) not in seeds
    sampled=P.world(env,'root-a',0)
    assert sampled.hands==env.hands and public_observation(sampled)==public_observation(env)
    assert sampled.wall!=env.wall and root_digest(env)==identity
    assert root_digest(P.world(env,'root-a',0))==root_digest(sampled)


def test_evaluation_slot_is_never_used_to_select_best_action():
    P=probe()
    cash=[[0,0] for _ in range(32)]
    for i in range(3):cash[i][1]=8
    for i in range(3,32):cash[i][1]=-2
    report=P.summarize_root(cash,0)
    assert report['first3_vs_remaining29']['selected_index']==1
    assert report['first3_vs_remaining29']['selection_mean_delta']==8
    assert report['first3_vs_remaining29']['evaluation_mean_delta']==-2
    assert report['last16_vs_first16']['selected_index']==0
    assert report['last16_vs_first16']['evaluation_mean_delta']==0

import copy
import importlib.util
import json
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('_test_net_cache_audit',ROOT/'diagnostics/20261117-recorded-profile/cache_audit.py')
A=importlib.util.module_from_spec(s);s.loader.exec_module(A)


def fixture():
    game=json.loads((A.HERE/'games/830000.json').read_text(encoding='utf8'));root=game['roots'][0]
    for line in (A.HERE/'net-model-v1/features-train.jsonl').read_text(encoding='utf8').splitlines():
        row=json.loads(line)
        if row['hand_id']=='830000' and row['root_id']==root['root_id']:return row,root
    raise AssertionError('registered first cache root absent')


def test_real_cached_row_reconciles_with_raw_and_reextracted_public_features():
    row,root=fixture();A.verify_row(row,root,830000)


@pytest.mark.parametrize('mutation',['cash','hu','world_order','public_x','baseline'])
def test_resealable_cached_mutations_are_rejected_against_raw(mutation):
    row,root=fixture();row=copy.deepcopy(row)
    if mutation=='cash':row['world_cash'][0]+=99
    if mutation=='hu':row['world_hu'][0]=1-row['world_hu'][0]
    if mutation=='world_order':row['world_ids'].reverse()
    if mutation=='public_x':row['x'][-1]=.123456789
    if mutation=='baseline':row['baseline']=not row['baseline']
    with pytest.raises(ValueError):A.verify_row(row,root,830000)

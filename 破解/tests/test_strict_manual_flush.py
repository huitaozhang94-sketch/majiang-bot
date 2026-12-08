import copy
import importlib
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/p) for p in ('srv','engine')]
import decider as C


def strict():
    assert importlib.util.find_spec('live_advice.strict_manual_flush') is not None,'strict explicit flush contract is missing'
    return importlib.import_module('live_advice.strict_manual_flush')


@pytest.mark.parametrize('index',range(3))
def test_real_selected_flush_never_discards_target_while_side_tiles_remain(index):
    S=strict();r=json.loads((ROOT/'tests/fixtures/manual_flush_20261118.json').read_text('utf-8'))[index]
    body=copy.deepcopy(r['body']);before=copy.deepcopy(body)
    result=S.apply_manual_plan(body,r['response'])
    assert result['action_type']=='discard'
    assert result['tile_label'].startswith('Tile(tong,')
    assert result['analysis']['manual_plan']['status']=='active'
    assert result['analysis']['manual_risk']['route_constraint']=='explicit_flush_side_clearance'
    assert body==before


def test_auto_path_and_human_win_suggestion_stay_unchanged():
    S=strict();b=json.loads((ROOT/'tests/fixtures/manual_flush_20261118.json').read_text('utf-8'))[0]['body']
    auto=copy.deepcopy(b);auto['manual_plan']['mode']='auto';auto['manual_plan']['suit']=None
    response=dict(action_type='discard',tile_label='Tile(tiao,8)')
    assert S.apply_manual_plan(auto,response) is response
    win=dict(action_type='hu',tile_label='',analysis={})
    assert S.apply_manual_plan(b,win)['action_type']=='hu'


def test_installed_strategy_can_compare_peng_and_gang_after_an_existing_pung(monkeypatch):
    body = json.loads((ROOT / 'tests/fixtures/peng_after_pung_20261118.json').read_text('utf8'))
    monkeypatch.setattr(C, 'MS', strict())
    result = C.decide_state(body)
    assert result['action_type'] == 'peng'
    cost = result['analysis']['call_pattern_cost']
    assert cost['status'] == 'complete'
    assert cost['ready_fan_before'] == [4.]
    assert cost['ready_fan_after'] == [4., 8.]

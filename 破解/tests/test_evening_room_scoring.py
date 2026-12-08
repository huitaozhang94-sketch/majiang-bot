"""One explicit room-scoring dependency serves core values and public features."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / 'diagnostics/20261117-terminal-return/frozen-source'
WORKER = ROOT / 'diagnostics/20261118-evening-room-scoring/native_teacher_worker.py'


def legacy_rules():
    spec = importlib.util.spec_from_file_location('_legacy_room_scoring_test', FROZEN / 'srv/room_rules.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def observation(*, zimo=False, middle=False, closed=False):
    from training.net_environment import NATIVE_OPTIONS
    from training.environment import tile
    hand = [2] * 3 + [5] * 3 + [6 if middle else 8] * 3 + [4]
    meld = [1 if middle else 0] * 3
    if closed:
        hand += meld
    if zimo:
        hand.append(4)
    own_melds = [] if closed else [{'type': 'peng', 'tiles': list(map(tile, meld)), 'from_who': 3}]
    river = [] if zimo else [tile(4)]
    state = {
        'hand': list(map(tile, hand)), 'melds': own_melds,
        'opponent_melds': {'1': [], '2': [], '3': []},
        'discards': {'0': [], '1': river, '2': [], '3': []}, 'river': river,
        'my_index': 0, 'dingque_suit': 2,
        'dingque_suits': {'0': 2, '1': 2, '2': 2, '3': 2},
        'won_players': [], 'is_my_turn': zimo, 'has_drawn': zimo,
        'remaining_tiles': 35, 'pending_tile': None if zimo else tile(4),
        'current_tile': None if zimo else tile(4),
        'pending_source': None if zimo else 1,
        'last_discard_player': None if zimo else 1,
        'pending_kind': None if zimo else 'discard',
        'passed_win_rule': 'higher_until_draw', 'passed_win_value': None,
        'room_options': dict(NATIVE_OPTIONS, byChaHuaZhuXianZhi=1),
    }
    if zimo:
        state['drawn_tile'] = tile(4)
    return {
        'state': state, 'room': '511135',
        'available': ['zimo', 'discard'] if zimo else ['hu', 'guo'],
        'use_rl': False, 'use_mabao': False, 'disable_risk_penalty': True,
        'ruleset': 'sichuan', 'overrides': {}, 'cooperative': False,
        'coop_huanpai': False, 'manual_plan': {'mode': 'auto', 'suit': None},
        'manual_hu': True, 'big_hand': {'level': 1, 'step_penalty': .6, 'min_draws': 6},
    }


def python_process(code, payload=None):
    result = subprocess.run(
        [sys.executable, '-B', '-c', code], input=json.dumps(payload),
        text=True, encoding='utf8', capture_output=True, cwd=ROOT, timeout=60,
        env=dict(os.environ, PYTHONIOENCODING='utf-8'),
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_evening_binding_preserves_room_options_and_prior_profile():
    from live_advice.evening_room_scoring import make_adapter, PROFILE
    legacy = legacy_rules()
    adapter = make_adapter(legacy)
    body = observation()
    before = copy.deepcopy(body)
    bound = adapter.bind(body)
    assert adapter.clear_multiplier(bound['state']) == 16
    assert bound['state'][legacy.KEY] == PROFILE
    assert bound['room'] == '511135'
    assert bound['state']['room_options']['byChaHuaZhuXianZhi'] == 1
    assert body == before
    old = copy.deepcopy(body)
    old['room'] = '178644'
    old['state']['room_options']['byChaHuaZhuXianZhi'] = 0
    assert adapter.bind(old) == legacy.bind(old)
    assert adapter.clear_multiplier(adapter.bind(old)['state']) == 16
    assert adapter.fingerprint(old['state']['room_options']) == legacy.RULES_SHA256


@pytest.mark.parametrize('room', ['030896', '998474', '654321', '178644'])
def test_verified_complete_options_apply_across_real_room_identifiers(room):
    from live_advice.evening_room_scoring import make_adapter, PROFILE
    legacy = legacy_rules()
    adapter = make_adapter(legacy)
    body = observation()
    body['room'] = room
    body['state'][legacy.KEY] = 'untrusted_supplied_marker'
    before = copy.deepcopy(body)
    bound = adapter.bind(body)
    assert adapter.clear_multiplier(bound['state']) == 16
    assert bound['state'][legacy.KEY] == PROFILE
    assert bound['room'] == room
    assert bound['state']['room_options'] == before['state']['room_options']
    assert body == before


@pytest.mark.parametrize('change', ['flag', 'extra_option', 'missing_option', 'old_profile'])
def test_unmatched_packet_cannot_spoof_verified_profile(change):
    from live_advice.evening_room_scoring import make_adapter, PROFILE
    legacy = legacy_rules()
    adapter = make_adapter(legacy)
    body = observation()
    body['state'][legacy.KEY] = PROFILE
    if change == 'flag':
        body['state']['room_options']['byChaHuaZhuXianZhi'] = 0
    elif change == 'extra_option':
        body['state']['room_options']['unverified_option'] = 1
    elif change == 'missing_option':
        del body['state']['room_options']['byDuiDuiHu2Fan']
    else:
        body['room'] = '178644'
        body['state'][legacy.KEY] = legacy.PROFILE
        body['state']['room_options']['byFengDing'] = 4
    result = adapter.bind(body)
    assert legacy.KEY not in result['state']
    assert adapter.clear_multiplier(result['state']) is None


@pytest.mark.parametrize('zimo,middle,closed,fan,payment', [
    (False, False, False, 16, 16),
    (True, False, False, 16, 32),
    (False, True, False, 32, 32),
    (True, True, False, 32, 32),
    (False, True, True, 64, 32),
    (True, True, True, 64, 32),
])
def test_frozen_native_entry_matches_full_environment_scoring(zimo, middle, closed, fan, payment):
    assert WORKER.is_file(), 'versioned native worker has not been implemented'
    body = observation(zimo=zimo, middle=middle, closed=closed)
    result = subprocess.run(
        [sys.executable, '-B', str(WORKER), str(FROZEN)],
        input=json.dumps(body) + '\n', text=True, encoding='utf8',
        capture_output=True, cwd=ROOT, timeout=60,
        env=dict(os.environ, PYTHONIOENCODING='utf-8'),
    )
    assert result.returncode == 0, result.stderr
    ready, reply = map(json.loads, result.stdout.splitlines())
    assert ready['ready'] is True
    assert 'error' not in reply, reply
    value = reply['response']['analysis']['hu_value']
    assert value['base_fan'] == fan
    assert value['known_pattern_per_payer_estimate'] == payment
    assert value['estimated_total_income'] == payment * (3 if zimo else 1)
    assert reply['scoring']['room'] == '511135'
    assert reply['scoring']['huazhu_ready_only'] == 1
    assert reply['scoring']['clear_multiplier'] == 16
    from training.evening_room_environment import EveningRoomEnvironment
    env = EveningRoomEnvironment(8080)
    env.hands[0] = [t['suit'] * 9 + t['rank'] - 1 for t in body['state']['hand']]
    env.melds[0] = [[t['suit'] * 9 + t['rank'] - 1 for t in m['tiles']] for m in body['state']['melds']]
    env.meld_kinds[0] = ['peng'] * len(env.melds[0])
    assert env.score_hand(0, extra=None if zimo else 4, zimo=zimo)['fan'] == fan
    assert env._value(0, extra=None if zimo else 4, zimo=zimo) == payment


def test_one_installed_dependency_serves_frozen_core_and_current_public_features():
    code = '''
import sys, json
from pathlib import Path
root=Path.cwd(); tree=root/'diagnostics/20261117-terminal-return/frozen-source'
sys.path[:0]=[str(tree/'srv'),str(tree/'engine'),str(root),str(tree)]
from live_advice.evening_room_scoring import install
adapter=install()
import decider, decision_value, room_rules
from training import terminal_features as F
body=json.loads(sys.stdin.read())
x=dict(zip(F.FEATURE_NAMES,F.features(body,{'type':'hu'})))
response=decider.decide_state(body)
print(json.dumps({'shared':decider.RR is decision_value.RR is room_rules is adapter,
 'feature':x['context_offer_known_pattern_div32'],
 'fan':response['analysis']['hu_value']['base_fan'],
 'idempotent':install() is adapter}))
'''
    result = python_process(code, observation())
    assert result == {'shared': True, 'feature': .5, 'fan': 16, 'idempotent': True}


def test_late_install_refuses_mixed_scoring_consumers():
    code = '''
import sys,json
from pathlib import Path
root=Path.cwd()
sys.path[:0]=[str(root/'srv'),str(root/'engine')]
import decision_value
from live_advice.evening_room_scoring import install
try:
 install()
except RuntimeError as error:
 print(json.dumps({'error':str(error)}))
else:
 print(json.dumps({'error':None}))
'''
    result = python_process(code)
    assert 'before' in result['error']
    assert 'decision_value' in result['error']

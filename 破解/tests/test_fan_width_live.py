import copy
import json
from pathlib import Path
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine'), str(ROOT)]
import decider
import fan_width
import advice_text

FIXTURE = ROOT / 'diagnostics/20261115-native-wholegame-lookahead/live-public-fixture.json'


def fixture():
    return json.loads(FIXTURE.read_text(encoding='utf8'))


def test_recorded_public_frame_reproduces_verified_change():
    case = fixture()
    original = copy.deepcopy(case['state'])
    result = fan_width.choose(case['state'], case['baseline'])
    assert result['changed'] and result['tile'] == case['expected']
    assert original == case['state']


def test_missing_or_inconsistent_public_information_keeps_baseline():
    case = fixture()
    for field in ('discards', 'dingque_suits', 'river', 'opponent_melds', 'won_players', 'remaining_tiles'):
        state = copy.deepcopy(case['state'])
        state.pop(field, None)
        assert fan_width.choose(state, case['baseline'])['tile'] == case['baseline']
    state = copy.deepcopy(case['state'])
    state['river'].append({'suit': 0, 'rank': 1})
    state['discards'] = {str(i): [] for i in range(4)}
    assert fan_width.choose(state, case['baseline'])['tile'] == case['baseline']


def test_expired_search_keeps_baseline():
    case = fixture()
    assert fan_width.choose(case['state'], case['baseline'], deadline=0)['reason'] == 'timeout'


def test_overlay_preserves_manual_and_non_discard_actions():
    case = fixture()
    state = case['state']; state['is_my_turn'] = True
    body = {'state': state, 'available': ['discard']}
    response = {'action_type': 'discard', 'tile_label': decider.label_of(case['baseline'])}
    with mock.patch.object(decider.FW, 'choose', return_value={'changed': True, 'tile': case['expected'], 'reason': 'fan_width_risk_guard'}):
        assert decider._apply_fan_width({**body, 'manual_plan': {'mode': 'flush'}}, response) == response
        assert decider._apply_fan_width({**body, 'available': ['discard', 'gang']}, response) == response
        assert decider._apply_fan_width(body, {'action_type': 'zimo'}) == {'action_type': 'zimo'}
        result = decider._apply_fan_width(body, response)
        assert result['tile_label'] == decider.label_of(case['expected'])
        assert result['analysis']['fan_width_policy']['changed']


def test_overlay_exception_and_illegal_output_keep_original():
    case = fixture(); state = case['state']; state['is_my_turn'] = True
    body = {'state': state, 'available': ['discard']}
    response = {'action_type': 'discard', 'tile_label': decider.label_of(case['baseline'])}
    with mock.patch.object(decider.FW, 'choose', side_effect=RuntimeError('unexpected')):
        assert decider._apply_fan_width(body, response) == response
    with mock.patch.object(decider.FW, 'choose', return_value={'changed': True, 'tile': 900}):
        assert decider._apply_fan_width(body, response) == response


def test_changed_choice_has_its_own_clear_explanation():
    case = fixture(); case['state']['is_my_turn'] = True
    body = {'state': case['state'], 'available': ['discard']}
    response = {'action_type': 'discard', 'tile_label': decider.label_of(case['baseline'])}
    result = decider._apply_fan_width(body, response)
    text = advice_text.describe(body, result)
    assert result['analysis']['fan_width_policy']['changed']
    assert '活听宽度和基础番值结构' in text and '不是实际胡率或收益' in text

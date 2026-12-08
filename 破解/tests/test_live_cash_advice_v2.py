import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine'), str(ROOT)]

import decider
from live_advice.adapter_v2 import ManualCashAdvice
from live_advice.ron_opening import OpeningTrackedCashAdvice
from training import confirmed_ron_budget as B
from training.public_win_search import _canonical_state


@pytest.fixture
def cash_case():
    folder = ROOT / 'diagnostics/20261117-confirmed-hu-value'
    model = json.loads((folder / 'combined-cash-model-v1/model.json').read_text(encoding='utf8'))
    game = json.loads((folder / 'combined-response-v2/games/830037.json').read_text(encoding='utf8'))
    observation = game['roots'][0]['observation']
    body = dict(
        copy.deepcopy(B.P.CONTROLS),
        state=_canonical_state(observation),
        room=observation['room'],
        available=observation['available'],
        diagnostic=True,
        device_id='cash-advice-v2-regression',
    )
    body['manual_plan'].update(generation=1, scope_id='cash-advice-v2-hand')
    return model, body


def start_adapter(model, body):
    adapter = ManualCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    opening = copy.deepcopy(body)
    opening['available'] = ['dingque']
    adapter(opening)
    return adapter


def assert_human_hu_preserved(result, base):
    assert result['action_type'] == base['action_type'] == 'hu'
    assert result.get('tile_label') == base.get('tile_label')
    advice = result['analysis']['win_cash_advice']
    assert advice['action'] is None
    assert advice['human_confirmation_required'] is True
    assert advice['execution_authorized'] is False
    stripped = copy.deepcopy(result)
    stripped['analysis'].pop('win_cash_advice')
    stripped['analysis'].pop('win_cash_status')
    stripped['analysis']['explanation'] = base['analysis'].get('explanation')
    assert stripped == base


def test_same_profile_advice_preserves_native_hu_and_repeated_offer(cash_case):
    model, body = cash_case
    adapter = start_adapter(model, body)
    base = decider.decide_state(body)
    result = adapter(body)
    assert_human_hu_preserved(result, base)
    assert result['analysis']['win_cash_advice']['suggested_action'] == {'type': 'guo'}
    assert result['analysis']['win_cash_status']['enabled'] is True
    assert result['analysis']['win_cash_status']['reason_code'] == 'advice_ready'
    assert adapter(body)['analysis']['win_cash_advice'] == result['analysis']['win_cash_advice']


def test_river_recovered_ron_tile_survives_canonicalization(cash_case):
    model, body = cash_case
    state = body['state']
    offered = copy.deepcopy(state['pending_tile'])
    state['river'].remove(offered)
    state['river'].append(offered)
    state['pending_tile'] = None
    state['current_tile'] = None
    hand = decider.hand_from_state(state)
    tile, source = decider._offered_tile(state, {'hu', 'guo'}, hand, len(state['melds']))
    assert tile == 12
    assert source == 'river+opponent_discard'
    adapter = start_adapter(model, body)
    result = adapter(body)
    assert_human_hu_preserved(result, decider.decide_state(body))
    assert result['analysis']['win_cash_status']['enabled'] is True


def test_matching_complete_rules_allow_another_room(cash_case):
    model, body = cash_case
    body['room'] = '511135'
    adapter = start_adapter(model, body)
    result = adapter(body)
    assert_human_hu_preserved(result, decider.decide_state(body))
    assert result['analysis']['win_cash_status']['enabled'] is True


def test_completed_exchange_control_does_not_disable_ron_advice(cash_case):
    model, body = cash_case
    body['coop_huanpai'] = True
    adapter = start_adapter(model, body)
    result = adapter(body)
    assert_human_hu_preserved(result, decider.decide_state(body))
    assert result['analysis']['win_cash_status']['enabled'] is True


def test_changed_huazhu_rule_is_visible_without_cash_advice(cash_case):
    model, body = cash_case
    body['room'] = '511135'
    body['state']['room_options']['byChaHuaZhuXianZhi'] = 1
    adapter = start_adapter(model, body)
    result = adapter(body)
    assert result['action_type'] == 'hu'
    assert 'win_cash_advice' not in result['analysis']
    status = result['analysis']['win_cash_status']
    assert status['enabled'] is False
    assert status['reason_code'] == 'rule_mismatch'
    assert status['message']
    assert 'byChaHuaZhuXianZhi' in json.dumps(status.get('differences'), ensure_ascii=False)


@pytest.mark.parametrize(
    ('key', 'value', 'reason'),
    [
        ('big_hand', {'level': 2, 'step_penalty': 0.5, 'min_draws': 8}, 'controls_mismatch'),
        ('manual_hu', False, 'manual_confirmation_disabled'),
        ('manual_plan', {'mode': 'seven_pairs', 'suit': None, 'generation': 1,
                         'scope_id': 'cash-advice-v2-hand'}, 'manual_plan'),
    ],
)
def test_incompatible_controls_explain_why_advice_is_inactive(cash_case, key, value, reason):
    model, body = cash_case
    body[key] = copy.deepcopy(value)
    adapter = start_adapter(model, body)
    base = decider.decide_state(body)
    result = adapter(body)
    assert result['action_type'] == base['action_type']
    assert 'win_cash_advice' not in result['analysis']
    status = result['analysis']['win_cash_status']
    assert status['enabled'] is False
    assert status['reason_code'] == reason
    assert status['message']


def test_first_seen_mid_hand_reports_opening_requirement(cash_case):
    model, body = cash_case
    adapter = ManualCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    result = adapter(body)
    assert result['action_type'] == 'hu'
    assert 'win_cash_advice' not in result['analysis']
    assert result['analysis']['win_cash_status']['reason_code'] == 'awaiting_opening'


def first_discard_frame(body):
    frame = copy.deepcopy(body)
    frame['available'] = ['discard']
    own = frame['state']['my_index']
    lacks = {str(p): p % 3 for p in range(4)}
    frame['state'].update(
        hand=[{'suit': 0, 'rank': r} for r in range(1, 10)] +
             [{'suit': 1, 'rank': r} for r in range(1, 6)],
        melds=[], opponent_melds={}, river=[], discards={}, won_players=[],
        present_seats=[0, 1, 2, 3], is_my_turn=True, game_over=False,
        current_tile=None, pending_tile=None, remaining_tiles=55,
        dingque_suit=lacks[str(own)], dingque_suits=lacks,
    )
    return frame


@pytest.mark.parametrize('opening_menu', (['dingque'], ['discard']))
def test_opening_can_follow_idle_frame_for_same_hand(cash_case, opening_menu):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    idle = first_discard_frame(body)
    idle['available'] = []
    adapter(idle)
    opening = first_discard_frame(body)
    opening['available'] = opening_menu
    adapter(opening)
    assert_human_hu_preserved(adapter(body), decider.decide_state(body))


def test_partial_snapshot_cannot_impersonate_first_discard(cash_case):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    first_discard = first_discard_frame(body)
    first_discard['state']['present_seats'].pop()
    adapter(first_discard)
    result = adapter(body)
    assert result['analysis']['win_cash_status']['reason_code'] == 'awaiting_opening'
    assert 'win_cash_advice' not in result['analysis']


def test_sanitized_peer_declarations_still_allow_physically_verified_opening(cash_case):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    frame = first_discard_frame(body)
    state = frame['state']
    state['dingque_suits'] = {str(state['my_index']): state['dingque_suit']}
    adapter(frame)
    assert_human_hu_preserved(adapter(body), decider.decide_state(body))


def test_pung_before_any_draw_does_not_certify_opening(cash_case):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    frame = first_discard_frame(body)
    state = frame['state']
    claimed = {'suit': 2, 'rank': 8}
    state['hand'] = state['hand'][:11]
    state['melds'] = [{'type': 'peng', 'tiles': [claimed] * 3}]
    state['discards'] = {str((state['my_index'] + 1) % 4): [claimed]}
    adapter(frame)
    assert adapter(body)['analysis']['win_cash_status']['reason_code'] == 'awaiting_opening'


def test_input_generation_change_keeps_first_offer_when_settings_are_unchanged(cash_case):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    adapter(first_discard_frame(body))
    body['manual_plan']['generation'] += 1
    assert_human_hu_preserved(adapter(body), decider.decide_state(body))


def test_input_generation_change_does_not_reopen_a_seen_offer(cash_case):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    adapter(first_discard_frame(body))
    assert 'win_cash_advice' in adapter(body)['analysis']
    body['manual_plan']['generation'] += 1
    assert adapter(body)['analysis']['win_cash_status']['reason_code'] == 'finished_hand'


def test_input_generation_change_with_strategy_change_does_not_reopen(cash_case):
    model, body = cash_case
    adapter = OpeningTrackedCashAdvice(decider.decide_state, model, model['producer_source'], decider)
    adapter(first_discard_frame(body))
    changed = copy.deepcopy(body)
    changed['manual_plan']['generation'] += 1
    changed['manual_hu'] = False
    adapter(changed)
    body['manual_plan']['generation'] += 2
    assert adapter(body)['analysis']['win_cash_status']['reason_code'] == 'finished_hand'


def test_manual_confirmation_change_does_not_reuse_cached_advice(cash_case):
    model, body = cash_case
    adapter = start_adapter(model, body)
    assert 'win_cash_advice' in adapter(body)['analysis']
    changed = copy.deepcopy(body)
    changed['manual_hu'] = False
    result = adapter(changed)
    assert 'win_cash_advice' not in result['analysis']
    assert result['analysis']['win_cash_status']['reason_code'] == 'manual_confirmation_disabled'


@pytest.mark.parametrize(
    ('key', 'value', 'reason'),
    [
        ('manual_hu', 1, 'manual_confirmation_disabled'),
        ('coop_huanpai', 0, 'controls_mismatch'),
    ],
)
def test_numeric_boolean_cannot_leave_cash_advice_in_rejected_response(cash_case, key, value, reason):
    model, body = cash_case
    body[key] = value
    adapter = start_adapter(model, body)
    base = decider.decide_state(body)
    result = adapter(body)
    status = result['analysis']['win_cash_status']
    assert status['enabled'] is False
    assert status['reason_code'] == reason
    assert 'win_cash_advice' not in result['analysis']
    assert result['analysis']['explanation'] == status['message'] + '\n\n' + base['analysis']['explanation']

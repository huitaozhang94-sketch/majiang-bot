"""Existing big-hand controls affect bounded, public-information choices."""
import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
try:
    import big_hand_strategy as B
except ModuleNotFoundError as exc:
    if exc.name != 'big_hand_strategy':
        raise
    B = None

REAL = json.loads((ROOT / 'tests/fixtures/big_hand_real.json').read_text(encoding='utf8'))['body']


def case(level=2, penalty=0, draws=8):
    b = copy.deepcopy(REAL)
    b['big_hand'] = {'level': level, 'step_penalty': penalty, 'min_draws': draws}
    return b


def baseline(b):
    s = b['state']; h = C.hand_from_state(s)
    return C._discard_resp(0, h, len(s.get('melds') or []), state=s)


def apply(b, response=None):
    assert B is not None, 'big-hand policy hook is required'
    return B.apply_big_hand(b, response if response is not None else baseline(b))


def test_absent_setting_preserves_original_response_object():
    b = case(); b.pop('big_hand'); r = baseline(b)
    assert apply(b, r) is r


@pytest.mark.parametrize('level,label,changed', [(0, 'Tile(wan,1)', False),
                                               (1, 'Tile(wan,1)', False),
                                               (2, 'Tile(tiao,1)', True)])
def test_actual_real_hand_distinguishes_all_three_aggression_levels(level, label, changed):
    result = apply(case(level=level))
    assert result['tile_label'] == label
    assert result['analysis']['big_hand_policy']['changed'] is changed


def test_level_two_reports_true_common_window_scores_and_real_risk():
    result = apply(case())
    policy = result['analysis']['big_hand_policy']
    assert policy['complete'] is True
    assert policy['scope'] == 'one_shanten_public_first_draw'
    current = policy['baseline']
    selected = next(c for c in policy['candidates'] if c['tile'] == 'Tile(tiao,1)' and c['route'] == 'FLUSH')
    assert current['windows'][3] == pytest.approx(0.22764183185)
    assert current['windows'][4] == pytest.approx(0.29949419002)
    assert selected['windows'][3] == pytest.approx(0.26717703349)
    assert selected['windows'][4] == pytest.approx(0.39174594964)
    # Sequence-aware inference changes the normalized opponent wait weights.
    # For 1wan, P0 contributes 2 * (.45*.14 + .55*3.2*.0076);
    # for 1tiao, P1/P2 contribute .45*(.24+.14) + .55*3.2*(.0095+.0032).
    assert current['loss_pressure'] == pytest.approx(0.152752)
    assert selected['loss_pressure'] == pytest.approx(0.193352)
    assert selected['scores'][3] < current['scores'][3]
    assert selected['scores'][4] > current['scores'][4]
    assert policy['settings'] == {'level': 2, 'step_penalty': 0.0, 'min_draws': 8}


def test_level_one_can_chase_when_real_public_lack_makes_both_windows_better():
    b = case(level=1)
    b['state']['dingque_suits'] = {'0': 2, '1': 2, '2': 2, '3': 1}
    result = apply(b)
    assert result['tile_label'].startswith('Tile(tiao,')
    assert result['analysis']['big_hand_policy']['changed'] is True


@pytest.mark.parametrize('penalty,label', [(0, 'Tile(tiao,1)'), (.05, 'Tile(tiao,1)'),
                                          (.06, 'Tile(wan,1)'), (.5, 'Tile(wan,1)')])
def test_step_penalty_is_subtracted_for_actual_ready_to_one_shanten_retreat(penalty, label):
    result = apply(case(penalty=penalty))
    assert result['tile_label'] == label
    policy = result['analysis']['big_hand_policy']
    selected = next(c for c in policy['candidates'] if c['tile'] == 'Tile(tiao,1)' and c['route'] == 'FLUSH')
    assert selected['step_cost'] == penalty


@pytest.mark.parametrize('min_draws,label', [(11, 'Tile(tiao,1)'), (12, 'Tile(wan,1)')])
def test_minimum_draws_means_future_own_rotations_not_remaining_wall_tiles(min_draws, label):
    result = apply(case(draws=min_draws))
    assert result['tile_label'] == label
    assert result['analysis']['big_hand_policy']['own_draws_available'] == 11


def test_explicit_winners_reduce_rotation_size_for_minimum_draw_gate():
    b = case(draws=8); b['state']['remaining_tiles'] = 20
    assert apply(b)['tile_label'] == 'Tile(wan,1)'
    # The remaining opponent lacks 条, so the route also remains favorable
    # after removing the finished players' risk contributions.
    b['state']['won_players'] = [1, 2]
    assert apply(b)['tile_label'].startswith('Tile(tiao,')


@pytest.mark.parametrize('remaining', [None, '44', True])
def test_unknown_wall_never_assumes_minimum_draws_are_available(remaining):
    b = case(); b['state']['remaining_tiles'] = remaining
    result = apply(b)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['reason_code'] == 'unknown_draw_horizon'


@pytest.mark.parametrize('settings', [
    {}, '2', {'level': 2}, {'level': True, 'step_penalty': 0, 'min_draws': 0},
    {'level': 3, 'step_penalty': 0, 'min_draws': 0},
    {'level': 2, 'step_penalty': -1, 'min_draws': 0},
    {'level': 2, 'step_penalty': float('nan'), 'min_draws': 0},
    {'level': 2, 'step_penalty': float('inf'), 'min_draws': 0},
    {'level': 2, 'step_penalty': '0.5', 'min_draws': 0},
    {'level': 2, 'step_penalty': 0, 'min_draws': True},
    {'level': 2, 'step_penalty': 0, 'min_draws': -1},
    {'level': 2, 'step_penalty': 0, 'min_draws': 109},
])
def test_bad_settings_keep_action_and_explain_rejection(settings):
    b = case(); b['big_hand'] = settings
    result = apply(b)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['reason_code'] == 'invalid_settings'
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize('manual', [{'mode': 'flush', 'suit': 0}, {'mode': 'seven_pairs', 'suit': None},
                                    {'mode': 'bad'}, 'flush'])
def test_explicit_manual_route_takes_priority_without_mutating_inputs(manual):
    b = case(); b['manual_plan'] = manual; r = baseline(b)
    saved = copy.deepcopy((b, r))
    result = apply(b, r)
    assert result['tile_label'] == r['tile_label']
    assert result['analysis']['big_hand_policy']['reason_code'] == 'manual_plan_priority'
    assert (b, r) == saved


@pytest.mark.parametrize('action', ['wait', 'hu', 'zimo', 'gang', 'peng', 'guo', 'dingquewan', 'huanpai'])
def test_non_discard_proposals_and_legal_wins_are_never_overridden(action):
    b = case(); r = {'action_type': action, 'reason': 'original', 'analysis': {'marker': 'keep'}}
    result = apply(b, r)
    assert result['action_type'] == action
    assert result['reason'] == 'original'
    assert result['analysis']['marker'] == 'keep'
    assert result['analysis']['big_hand_policy']['changed'] is False


def test_gang_pass_menu_does_not_emit_discard_even_if_base_proposal_is_stale():
    b = case(); b['available'] = ['gang', 'pass']
    result = apply(b)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['changed'] is False


def test_forced_lack_cannot_be_broken_by_big_hand_settings():
    b = case(); b['state']['dingque_suit'] = 0
    result = apply(b)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['reason_code'] == 'forced_lack'


def test_successful_override_rebuilds_analysis_and_keeps_inputs_unchanged():
    b = case(); b['manual_plan'] = {'mode': 'auto'}; r = baseline(b)
    r['analysis'].update(route='FAST', decision_candidates=[{'tile': 'stale'}], explanation='stale')
    saved = copy.deepcopy((b, r))
    result = apply(b, r)
    assert result['tile_label'] == 'Tile(tiao,1)'
    assert result['analysis']['route'] == 'FLUSH'
    assert 'decision_candidates' not in result['analysis']
    assert 'explanation' not in result['analysis']
    assert (b, r) == saved


def test_timeout_discards_complete_group_and_keeps_baseline():
    b = case(); r = baseline(b)
    assert B is not None
    with patch.object(B, 'monotonic', side_effect=[0.0, 10.0]):
        result = apply(b, r)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['complete'] is False
    assert result['analysis']['big_hand_policy']['reason_code'] == 'budget_exhausted'


def test_dead_public_flush_material_does_not_get_high_fan_score():
    b = case()
    # Every target suit copy outside our hand is publicly spent. Hidden
    # opponent hands remain unknown and are never filled into the fixture.
    b['state']['river'] = [C.V.tile(c) for c in range(9)
                           for _ in range(4 - C.hand_from_state(b['state']).count(c))]
    b['state']['discards'] = {}
    result = apply(b)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert not result['analysis']['big_hand_policy']['changed']


def test_huge_integer_penalty_is_rejected_without_numeric_overflow():
    b = case(); b['big_hand']['step_penalty'] = 10 ** 1000
    result = apply(b)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['reason_code'] == 'invalid_settings'


@pytest.mark.parametrize('penalty', [0, 100])
def test_real_model_can_select_seven_pairs_at_same_actual_shanten_without_step_cost(penalty):
    hand = C.E.parse_hand('1122334455万1235筒')
    b = {'state': {'hand': [C.V.tile(c) for c in hand], 'melds': [], 'my_index': 0,
                  'is_my_turn': True, 'dingque_suit': 2, 'remaining_tiles': 40,
                  'river': [], 'discards': {}, 'dingque_suits': {'0': 2, '1': 1, '2': 1, '3': 1}},
         'available': ['discard'], 'big_hand': {'level': 2, 'step_penalty': penalty, 'min_draws': 8}}
    result = apply(b, C._discard_resp(0, hand, 0, state=b['state']))
    assert result['tile_label'] == 'Tile(tong,1)'
    assert result['analysis']['route'] == 'QIDUI'
    policy = result['analysis']['big_hand_policy']
    selected = next(c for c in policy['candidates'] if c['tile'] == 'Tile(tong,1)')
    assert selected['shanten'] == policy['baseline']['shanten'] == 1
    assert selected['step_cost'] == 0
    assert selected['first_draw_copies'] == 9
    # 94 unseen copies, nine first-draw improvements, then three live copies
    # of the remaining singleton. The only scored wins are legal seven pairs.
    assert selected['windows'][4] == pytest.approx(9 / 94 * 8 * (1 - 90*89*88 / (93*92*91)))


def test_last_analysis_operation_over_budget_discards_all_candidate_results():
    b = case(); r = baseline(b)
    assert B is not None
    clock = [B.monotonic()]
    original = C._discard_resp
    def late_analysis(*args, **kwargs):
        result = original(*args, **kwargs)
        clock[0] += 10
        return result
    with patch.object(B, 'monotonic', side_effect=lambda: clock[0]), patch.object(C, '_discard_resp', side_effect=late_analysis):
        result = apply(b, r)
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['big_hand_policy']['complete'] is False
    assert result['analysis']['big_hand_policy']['reason_code'] == 'budget_exhausted'

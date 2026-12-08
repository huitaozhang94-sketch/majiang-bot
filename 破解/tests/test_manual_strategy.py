"""Manual routes preserve legality while overriding automatic route preferences."""
import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
try:
    from manual_strategy import apply_manual_plan
except ModuleNotFoundError as exc:
    if exc.name != 'manual_strategy':
        raise
    apply_manual_plan = None

REAL = {r['name']: r['body'] for r in json.loads(
    (ROOT / 'tests/fixtures/manual_strategy_real.json').read_text(encoding='utf8'))}


def plan(mode='flush', suit=0):
    return {'mode': mode, 'suit': suit, 'generation': 7, 'scope_id': 'table-a/hand-2'}


def body(spec='123456789万125筒99条', available=('discard',), **state):
    s = {'hand': [C.V.tile(c) for c in C.E.parse_hand(spec)], 'melds': [],
         'my_index': 0, 'is_my_turn': True, 'dingque_suit': 2,
         'river': [], 'discards': {}, 'opponent_melds': {}, 'remaining_tiles': 40}
    s.update(state)
    return {'state': s, 'available': list(available), 'manual_plan': plan()}


def apply(b, response=None):
    assert apply_manual_plan is not None, 'manual strategy hook is required'
    return apply_manual_plan(b, response or {'action_type': 'discard', 'tile_label': 'Tile(wan,1)'})


@pytest.mark.parametrize('p', [None, {'mode': 'auto'}, plan('auto', None)])
def test_auto_preserves_exact_response_and_does_not_add_analysis(p):
    b = body()
    if p is None:
        b.pop('manual_plan')
    else:
        b['manual_plan'] = p
    response = {'action_type': 'discard', 'tile_label': 'Tile(wan,1)', 'analysis': {'route': 'FAST'}}
    result = apply(b, response)
    assert result is response
    assert result['analysis'] == {'route': 'FAST'}


def test_forced_lack_has_priority_over_flush_and_pair_preservation():
    for p in (plan(), plan('seven_pairs', None)):
        b = body(); b['manual_plan'] = p
        result = apply(b)
        assert result['tile_label'] == 'Tile(tiao,9)'
        assert result['analysis']['manual_plan']['status'] == 'active'


def test_flush_clears_side_tiles_even_when_ordinary_ready_hand_gets_worse():
    # 123456万 / 12345678筒 can discard 8筒 and wait on 7筒. Removing
    # a 万 instead costs ordinary shanten, but is required for the target.
    b = body('123456万12345678筒'); b['manual_plan'] = plan(suit=1)
    result = apply(b, {'action_type': 'discard', 'tile_label': 'Tile(tong,8)', 'analysis': {'route': 'FAST'}})
    assert result['tile_label'].startswith('Tile(wan,')
    assert result['analysis']['shanten'] == 1
    assert result['analysis']['route'] == 'FLUSH'


def test_real_kong_counts_as_target_material_and_inputs_are_immutable():
    b = copy.deepcopy(REAL['flush_22:34:00']); b['manual_plan'] = plan(suit=2)
    response = {'action_type': 'discard', 'tile_label': 'Tile(tiao,9)', 'analysis': {'route': 'FAST'}}
    saved = copy.deepcopy((b, response))
    result = apply(b, response)
    assert result['tile_label'].startswith('Tile(wan,')
    meta = result['analysis']['manual_plan']
    assert (meta['mode'], meta['suit'], meta['generation'], meta['scope_id'], meta['status']) == (
        'flush', 2, 7, 'table-a/hand-2', 'active')
    assert (b, response) == saved


@pytest.mark.parametrize('name', ['pairs_76', 'pairs_79'])
def test_real_six_pairs_discard_third_one_and_keep_three_live_sixes(name):
    b = copy.deepcopy(REAL[name]); b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b, {'action_type': 'discard', 'tile_label': 'Tile(tong,7)'})
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['manual_plan']['pairs'] == 6
    assert result['analysis']['manual_plan']['improving_tiles'] == {'Tile(tong,6)': 3}


def test_real_quad_counts_as_two_pairs_and_is_not_opened():
    b = copy.deepcopy(REAL['pairs_130']); b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b, {'action_type': 'gang', 'tile_label': 'Tile(tiao,6)', 'gang_kind': 'an'})
    assert result['action_type'] == 'guo'
    # Only after the game exposes discard can the exact same hand be ranked.
    b['available'] = ['discard']; b['state']['pending_actions'] = []
    result = apply(b, {'action_type': 'discard', 'tile_label': 'Tile(tiao,6)'})
    assert result['tile_label'] != 'Tile(tiao,6)'
    assert result['analysis']['manual_plan']['pairs'] == 5
    assert result['analysis']['manual_plan']['quads'] == 1


def test_pairs_discard_dead_singleton_and_keep_live_singleton():
    b = body('1122334455万6678筒', river=[C.V.tile(15)] * 3)
    b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b)
    assert result['tile_label'] == 'Tile(tong,7)'
    assert result['analysis']['manual_plan']['improving_tiles'] == {'Tile(tong,8)': 3}


@pytest.mark.parametrize('mode,suit', [('flush', 0), ('seven_pairs', None)])
def test_incompatible_call_uses_explicit_pass_before_discard_menu(mode, suit):
    b = body('111123456万125筒99条', available=('gang', 'pass'))
    b['manual_plan'] = plan(mode, suit)
    result = apply(b, {'action_type': 'gang', 'tile_label': 'Tile(tiao,9)', 'gang_kind': 'an'})
    assert result['action_type'] == 'guo'
    assert 'tile_label' not in result


def test_seven_pairs_never_takes_pung_even_if_automatic_recommends_it():
    b = body('1122334455万678筒', available=('peng', 'guo'), is_my_turn=False,
             pending_tile=C.V.tile(0))
    b['manual_plan'] = plan('seven_pairs', None)
    assert apply(b, {'action_type': 'peng', 'tile_label': 'Tile(wan,1)'})['action_type'] == 'guo'


def test_flush_preserves_legal_target_pung_and_rejects_other_suit():
    b = body('1122334455万678筒', available=('peng', 'guo'), is_my_turn=False,
             pending_tile=C.V.tile(0))
    assert apply(b, {'action_type': 'peng', 'tile_label': 'Tile(wan,1)'})['action_type'] == 'peng'
    b['manual_plan'] = plan(suit=1)
    assert apply(b, {'action_type': 'peng', 'tile_label': 'Tile(wan,1)'})['action_type'] == 'guo'


def test_cannot_pass_forbidden_call_when_pass_button_is_missing():
    b = body(available=('gang',))
    b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b, {'action_type': 'gang', 'tile_label': 'Tile(wan,1)'})
    assert result['action_type'] == 'wait'
    assert result['analysis']['manual_plan']['status'] == 'blocked'


@pytest.mark.parametrize('p,groups,dq', [
    (plan(), [{'type': 'peng', 'tiles': [C.V.tile(9)] * 3}], 2),
    (plan(), [], 0),
    (plan(), [{'type': 'gang', 'tiles': []}], 2),
    (plan('seven_pairs', None), [{'type': 'gang', 'tiles': [C.V.tile(0)] * 4}], 2),
])
def test_irreversible_route_conflicts_block_instead_of_silently_switching(p, groups, dq):
    b = body(melds=groups, dingque_suit=dq); b['manual_plan'] = p
    result = apply(b)
    assert result['action_type'] == 'wait'
    assert result['analysis']['manual_plan']['status'] == 'blocked'
    assert result['analysis']['manual_plan']['reason']


@pytest.mark.parametrize('action', ['hu', 'zimo'])
def test_available_win_suggestion_is_preserved_even_if_manual_route_is_blocked(action):
    b = body(dingque_suit=0)
    response = {'action_type': action, 'tile_label': 'Tile(tong,1)', 'analysis': {'hu_value': {'base_fan': 4}}}
    result = apply(b, response)
    assert result['action_type'] == action
    assert result['analysis']['hu_value'] == {'base_fan': 4}
    assert result['analysis']['manual_plan']['status'] == 'blocked'


@pytest.mark.parametrize('available,spec,is_turn', [
    (['discard'], '1122334455万678筒', True),
    (['discard'], '1122334455万6789筒', False),
    (['gang', 'guo'], '1122334455万6789筒', True),
])
def test_original_wait_cannot_be_bypassed_by_manual_plan(available, spec, is_turn):
    b = body(spec, available=available, is_my_turn=is_turn)
    result = apply(b, {'action_type': 'wait', 'reason': '等待状态同步', 'analysis': {'warning': '等待状态同步'}})
    assert result['action_type'] == 'wait'
    assert result['reason'] == '等待状态同步'


@pytest.mark.parametrize('p', [
    {'mode': 'bogus'}, plan(suit=3), plan(suit=True), plan(suit=None),
    plan() | {'generation': -1}, plan() | {'generation': True},
    plan() | {'scope_id': ''}, plan('seven_pairs', 1), 'flush',
])
def test_invalid_plan_is_fail_closed_and_never_changes_intent(p):
    b = body(); b['manual_plan'] = p
    result = apply(b)
    assert result['action_type'] == 'wait'
    assert result['analysis']['manual_plan']['status'] == 'blocked'


def test_flush_dingque_never_selects_manual_target():
    b = body('12万345678筒12345条', available=('dingque',), dingque_suit=None)
    result = apply(b, {'action_type': 'dingquewan', 'suit': 0})
    assert result['action_type'] == 'dingquetiao'
    assert result['suit'] == 2


def test_dingque_restricted_to_target_button_blocks_without_click():
    b = body(available=('dingquewan',), dingque_suit=None)
    result = apply(b, {'action_type': 'dingquewan', 'suit': 0})
    assert result['action_type'] == 'wait'
    assert result['analysis']['manual_plan']['status'] == 'blocked'


def test_seven_pairs_dingque_preserves_pairs_over_equal_size_singletons():
    b = body('1122万3456筒77889条', available=('dingque',), dingque_suit=None)
    b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b, {'action_type': 'dingquewan', 'suit': 0})
    assert result['suit'] == 1


def test_flush_exchange_uses_three_side_tiles_of_one_suit():
    b = body('1234567万123筒456条', available=('huanpai',), dingque_suit=None)
    result = apply(b, {'action_type': 'huanpai', 'huanpai_tiles': ['Tile(wan,1)'] * 3})
    chosen = result['huanpai_tiles']
    assert len(chosen) == 3
    assert all(t.startswith('Tile(tong,') for t in chosen) or all(t.startswith('Tile(tiao,') for t in chosen)


def test_seven_pairs_exchange_does_not_break_a_quad_when_three_singletons_are_available():
    b = body('1111万234筒556677条', available=('huanpai',), dingque_suit=None)
    b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b, {'action_type': 'huanpai', 'huanpai_tiles': ['Tile(wan,1)'] * 3})
    assert result['huanpai_tiles'] == ['Tile(tong,2)', 'Tile(tong,3)', 'Tile(tong,4)']


@pytest.mark.parametrize('bad_hand', [[], [C.V.tile(0)] * 14, [{'suit': 9, 'rank': 1}] * 14])
def test_incomplete_or_impossible_snapshot_never_produces_manual_action(bad_hand):
    b = body(hand=bad_hand)
    result = apply(b)
    assert result['action_type'] == 'wait'
    assert result['analysis']['manual_plan']['status'] == 'blocked'


def test_flush_obeys_lack_recorded_only_in_per_seat_map():
    b = body('123456789万1122筒3条', dingque_suit=None, dingque_suits={'0': 1})
    result = apply(b)
    assert result['tile_label'].startswith('Tile(tong,')


@pytest.mark.parametrize('kind,spec,groups', [
    ('an', '111123456789万12筒', []),
    ('bu', '1456789万1234筒', [{'type': 'peng', 'tiles': [C.V.tile(0)] * 3}]),
])
def test_flush_accepts_valid_target_concealed_or_added_kong(kind, spec, groups):
    b = body(spec, available=('gang', 'pass'), melds=groups)
    result = apply(b, {'action_type': 'gang', 'gang_kind': kind, 'tile_label': 'Tile(wan,1)'})
    assert result['action_type'] == 'gang'
    assert result['gang_kind'] == kind


def test_flush_rejects_stale_target_call_with_wrong_current_offer():
    b = body('1122334455万678筒', available=('peng', 'guo'), is_my_turn=False,
             pending_tile=C.V.tile(9))
    result = apply(b, {'action_type': 'peng', 'tile_label': 'Tile(wan,1)'})
    assert result['action_type'] == 'guo'


def test_flush_exchange_only_target_has_three_still_keeps_same_route():
    b = body('123456789万12筒34条', available=('huanpai',), dingque_suit=None)
    result = apply(b, {'action_type': 'huanpai'})
    assert len(result['huanpai_tiles']) == 3
    assert all(t.startswith('Tile(wan,') for t in result['huanpai_tiles'])
    assert result['analysis']['manual_plan']['mode'] == 'flush'
    assert result['analysis']['manual_plan']['status'] == 'active'
    assert '不足' in result['reason']


@pytest.mark.parametrize('pending_field', ['pending_actions', 'pending', 'actions'])
def test_pending_menu_aliases_authorize_only_current_action(pending_field):
    b = body(available=())
    b['state'][pending_field] = ['discard']
    result = apply(b)
    assert result['action_type'] == 'discard'
    assert result['tile_label'] == 'Tile(tiao,9)'


def test_missing_explicit_discard_menu_does_not_infer_it_from_turn():
    result = apply(body(available=()))
    assert result['action_type'] == 'wait'


def test_cross_suit_flush_target_cannot_override_pending_hu_sync_wait():
    b = body('1122334455万678筒', available=('hu', 'guo'), is_my_turn=False)
    result = apply(b, C._wait('胡牌快照尚未校验'))
    assert result['action_type'] == 'wait'
    assert result['reason'] == '胡牌快照尚未校验'


def test_manual_flush_can_pung_target_when_auto_keeps_mixed_ready_route():
    b = body('1122334455万678筒', available=('peng', 'guo'), is_my_turn=False,
             pending_tile=C.V.tile(0))
    automatic = C._decide_state(b)
    assert automatic['action_type'] == 'guo'
    result = apply(b, automatic)
    assert result['action_type'] == 'peng'
    assert result['tile_label'] == 'Tile(wan,1)'
    assert result['analysis']['manual_call_comparison']['target_shanten_before'] == 2
    assert result['analysis']['manual_call_comparison']['target_shanten_after'] == 1


def test_manual_flush_does_not_create_target_pung_when_offer_is_unconfirmed():
    b = body('1122334455万678筒', available=('peng', 'guo'), is_my_turn=False)
    result = apply(b, C._wait('缺少待响应牌'))
    assert result['action_type'] == 'wait'


def test_fallback_lack_map_also_filters_wait_analysis():
    b = body('1122334455万6678筒', dingque_suit=None, dingque_suits={'0': 1})
    b['manual_plan'] = plan('seven_pairs', None)
    result = apply(b)
    assert result['tile_label'].startswith('Tile(tong,')
    assert result['analysis']['waits'] == {}


def test_target_pung_cannot_claim_a_fifth_physical_copy():
    b = body('111123456万1234筒', available=('peng', 'guo'), is_my_turn=False,
             pending_tile=C.V.tile(0))
    result = apply(b, {'action_type': 'peng', 'tile_label': 'Tile(wan,1)'})
    assert result['action_type'] != 'peng'


@pytest.mark.parametrize('target,spec,lack', [
    (0, '123456789万123筒12条', 2),
    (1, '123456789筒123条12万', 0),
    (2, '123456789条123万12筒', 1),
])
def test_all_target_suit_indices_use_engine_suit_order(target, spec, lack):
    b = body(spec, dingque_suit=lack); b['manual_plan'] = plan(suit=target)
    result = apply(b)
    assert not result['tile_label'].startswith(('Tile(wan,', 'Tile(tong,', 'Tile(tiao,')[target])
    assert result['analysis']['manual_plan']['suit'] == target


@pytest.mark.parametrize('available,response', [
    (['discard'], {'action_type': 'discard', 'tile_label': 'Tile(wan,1)'}),
    (['dingque'], {'action_type': 'dingquetiao', 'suit': 2}),
    (['huanpai'], {'action_type': 'huanpai', 'huanpai_tiles': ['Tile(wan,1)'] * 3}),
])
def test_missing_seven_pairs_suit_blocks_in_every_stage_without_mutation(available, response):
    b = body('1122334455万6678筒', available=available)
    b['manual_plan'] = {'mode': 'seven_pairs', 'generation': 7, 'scope_id': 'table-a/hand-2'}
    saved = copy.deepcopy((b, response))
    result = apply(b, response)
    assert result['action_type'] == 'wait'
    assert result['analysis']['manual_plan']['status'] == 'blocked'
    assert result['analysis']['manual_plan']['reason']
    assert (b, response) == saved

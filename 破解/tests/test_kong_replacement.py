import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C


def test_offered_added_kong_can_precede_discarding_last_missing_suit_tile():
    # 2026-11-19 22:32:10: drew the fourth 1筒 while still holding 7条.
    hand = C.E.parse_hand('345569万1477筒7条')
    state = {
        'hand': [C.V.tile(code) for code in hand],
        'my_index': 0,
        'is_my_turn': True,
        'drawn_tile': C.V.tile(9),
        'dingque_suit': 2,
        'dingque_suits': {'0': 2, '1': 0, '2': 1, '3': 1},
        'remaining_tiles': 41,
        'melds': [{'type': 'peng', 'tiles': [C.V.tile(9)] * 3, 'from_who': 3}],
    }
    response = C.decide_state({'state': state, 'available': ['gang', 'pass']})
    assert response['action_type'] == 'gang', response['reason']
    assert response['tile_label'] == 'Tile(tong,1)'
    assert response['gang_kind'] == 'bu'

    after, count, replacement_state = C.V.kong_state(hand, 1, 9, 'bu', state)
    replacement_state['drawn_tile'] = C.V.tile(11)
    replacement_state['hand'] = [C.V.tile(code) for code in after + [11]]
    followup = C.decide_state({'state': replacement_state, 'available': ['discard']})
    assert followup['action_type'] == 'discard'
    assert followup['tile_label'] == 'Tile(tiao,7)'


def test_kong_of_the_missing_suit_itself_is_still_rejected():
    hand = C.E.parse_hand('123456万1234筒7777条')
    state = {'dingque_suit': 2, 'remaining_tiles': 41, 'melds': []}

    ok, reason = C._gang_value_ok(hand, 0, 24, 'an', state)

    assert not ok
    assert '缺门条不杠' in reason


def test_actual_added_kong_explains_replacement_draws_without_promising_win():
    body = json.loads((ROOT/'tests/fixtures/bugang_002923.json').read_text(encoding='utf8'))
    response = C.decide_state(body)
    assert response['action_type'] == 'guo'
    assert '补摸直接胡0张' in response['reason']
    assert '恢复活听11张' in response['reason']
    assert '未见不等于牌墙' in response['reason']


def test_dead_ready_baseline_does_not_block_viable_added_kong():
    body = json.loads((ROOT/'tests/fixtures/bugang_dead_224919.json').read_text(encoding='utf8'))
    response = C.decide_state(body)
    assert response['action_type'] == 'gang'
    assert response['tile_label'] == 'Tile(wan,7)'
    assert response['gang_kind'] == 'bu'


def test_fifth_physical_copy_anywhere_in_own_hand_or_melds_blocks_kong():
    body = json.loads((ROOT/'tests/fixtures/bugang_dead_224919.json').read_text(encoding='utf8'))
    state = body['state']
    state['hand'][0] = C.V.tile(5)
    state['hand'][-1] = C.V.tile(5)
    result = C.decide_state(body)
    assert result['action_type'] == 'guo'
    assert '超过4张' in result['reason']


def test_public_river_fifth_copy_blocks_exposed_kong():
    hand = C.E.parse_hand('123456999万1235筒')
    offered = C.V.tile(8)
    state = {'hand': [C.V.tile(c) for c in hand], 'my_index': 0,
             'dingque_suit': 2, 'remaining_tiles': 40,
             'river': [offered, offered], 'pending_tile': offered, 'melds': []}
    ok, reason = C._gang_value_ok(hand, 0, 8, 'ming', state)
    assert not ok and '超过4张' in reason


def test_mirrored_discard_history_and_current_river_are_not_counted_twice():
    hand = C.E.parse_hand('123456999万1235筒')
    offered = C.V.tile(8)
    state = {'hand': [C.V.tile(c) for c in hand], 'my_index': 0,
             'dingque_suit': 2, 'remaining_tiles': 40, 'melds': [],
             'river': [offered], 'discards': {'1': [offered]}, 'pending_tile': offered}
    _, reason = C._gang_value_ok(hand, 0, 8, 'ming', state)
    assert '超过4张' not in reason
    state['river'] = []
    _, reason = C._gang_value_ok(hand, 0, 8, 'ming', state)
    assert '超过4张' not in reason


def test_opponent_meld_and_own_hand_cannot_have_five_copies():
    body = json.loads((ROOT/'tests/fixtures/bugang_dead_224919.json').read_text(encoding='utf8'))
    state = body['state']
    # Own hand plus own pung already contains four 7wan; a public opponent
    # pung of the same tile makes the decoded snapshot physically impossible.
    state['opponent_melds'] = {'1': [{'type': 'peng', 'tiles': [C.V.tile(6)] * 3}]}
    result = C.decide_state(body)
    assert result['action_type'] == 'guo' and '超过4张' in result['reason']


def test_single_remaining_copy_is_immediate_win_and_never_counted_twice():
    hand = C.E.parse_hand('1122334455667万')
    visible = {code: 4 for code in range(27)}
    visible[6] = 3
    assert C._kong_replacement_outs(hand, 0, {'dingque_suit': 2}, visible,
                                   C.monotonic()+2) == (1, 0)
    visible[6] = 4
    assert C._kong_replacement_outs(hand, 0, {'dingque_suit': 2}, visible,
                                   C.monotonic()+2) == (0, 0)


def test_expired_calculation_has_no_partial_result():
    hand = C.E.parse_hand('1122334455667万')
    assert C._kong_replacement_outs(hand, 0, {'dingque_suit': 2}, {},
                                   C.monotonic()-1) is None


def test_legal_win_with_added_kong_menu_remains_human_win_proposal():
    hand = C.E.parse_hand('12344万456条')
    tiles = lambda c: [C.V.tile(c)]*3
    body = {'state': {'hand': [C.V.tile(c) for c in hand], 'my_index': 0,
             'is_my_turn': True, 'dingque_suit': 1, 'remaining_tiles': 30,
             'melds': [{'type': 'peng', 'tiles': tiles(23), 'from_who': 1},
                       {'type': 'peng', 'tiles': tiles(18), 'from_who': 2}]},
            'available': ['hu', 'gang', 'pass'], 'manual_hu': True}
    assert C.decide_state(body)['action_type'] in ('hu', 'zimo')


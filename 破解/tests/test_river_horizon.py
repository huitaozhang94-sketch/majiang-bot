import copy
import json
from pathlib import Path
from time import monotonic

import pytest

from live_advice import river_horizon as horizon
from srv.tile_state import tile_code, visible_counts


@pytest.fixture
def board(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    for folder in ('srv', 'engine'):
        monkeypatch.syspath_prepend(str(root / folder))
    record = json.loads((root / 'tests/fixtures/direct_flush_20261118.json').read_text('utf8'))
    return record['body']['state']


def compare(board, choices, budget=4):
    return horizon.compare(board, [tile_code(t) for t in board['hand']], len(board['melds']),
                           choices, monotonic() + budget)


def test_shared_board_is_symmetric_and_public_only(board):
    original = copy.deepcopy(board)
    report = compare(board, [13, 19])
    assert board == original
    board.update(wall=[13] * 55, hands=[[19] * 13] * 4, future_draws=[13], outcome=42)
    assert compare(board, [19, 13]) == report
    assert report['complete'] and report['wall_tiles'] == 47
    assert not report['room_scoring_available']
    visible = visible_counts(board)
    for code, record in report['candidates'].items():
        assert set(record['scenario_net']) == set(horizon.SCENARIOS)
        assert 0 <= record['ron_chance'] + record['self_draw_chance'] <= 1
        assert record['net_value'] == pytest.approx(record['win_value'] - record['risk_cost'])
        assert record['win_value'] == pytest.approx(record['ron_win_value'] + record['self_draw_win_value'])
        assert not report['rival_self_draw_modeled']
        assert record['patterns_by_gross_value']
        assert sum(record['patterns_by_gross_value'].values()) == pytest.approx(record['win_value'])
        assert record['risk_cost'] == pytest.approx(record['immediate_risk'] + record['expected_future_risk'])
        assert record['net_value'] == compare(board, [code])['candidates'][code]['net_value']
        for branch in record['first_draw_branches']:
            draw = branch['draw']
            assert visible.get(draw, 0) < 4
            assert all(visible.get(t, 0) + (t == draw) < 4 for t in branch['waits'])
    a, b = (report['candidates'][c] for c in (13, 19))
    assert a['opponent_sequences'][0] == [[11, 12]]
    assert not a['opponent_sequences'][3]
    assert b['opponent_sequences'][0] == [[20, 21]]
    assert a['win_value'] > b['win_value'] and a['immediate_risk'] > b['immediate_risk']


def test_missing_seats_illegal_and_expired_never_rank_partial_candidates(board):
    assert compare(board, [13, 19], -1)['candidates'] == {}
    assert compare(board, [1, 13])['candidates'] == {}
    board['won_players'] = [3]
    assert compare(board, [13])['candidates'] == {}


def test_third_draw_expands_existing_routes_without_changing_two_draw_default(board):
    hand = [tile_code(t) for t in board['hand']]
    meld_k = len(board['melds'])
    wall = (47, 47)
    two = horizon.compare(board, hand, meld_k, [13, 19], monotonic()+5, wall_range=wall)
    three = horizon.compare(board, hand, meld_k, [13, 19], monotonic()+15, wall_range=wall, horizon=3)
    assert two['horizon'] == 2 and three['horizon'] == 3
    assert set(two['candidates']) == set(three['candidates']) == {13, 19}
    assert any(row['third_draw_win_value'] > 0 for row in three['candidates'].values())
    assert any(branch['next_discard'] != branch['next_discard_two_draws']
               for row in three['candidates'].values() for branch in row['first_draw_branches'])
    for row in three['candidates'].values():
        assert row['risk_cost'] + row['rival_self_draw_cost'] + row['net_value'] == pytest.approx(row['win_value'])
        assert 0 <= row['self_draw_chance'] + row['ron_chance'] <= 1
    short = horizon.compare(board, hand, meld_k, [13, 19], monotonic()+5, wall_range=(8,8), horizon=3)
    assert not short['complete'] and short['candidates'] == {}


def test_two_retired_seats_keep_stock_but_do_not_pay_again(board):
    opponents = [seat for seat in range(4) if seat != board['my_index']]
    board['won_players'] = opponents[:2]
    hand = [tile_code(t) for t in board['hand']]
    board['remaining_tiles'] = 53
    report = horizon.compare(board, hand, len(board['melds']), [13, 19],
                             monotonic() + 4, wall_range=(45, 47))
    assert report['complete'] and report['active_payers'] == 1
    assert report['rival_self_draw_modeled']
    for row in report['candidates'].values():
        scenarios = row['scenario_details']
        assert len(scenarios) == 12
        assert {int(name.split(':')[0]) for name in scenarios} == {45, 46, 47}
        assert {int(name.split(':')[1]) for name in scenarios if name.startswith('46:')} == set(opponents[:2])
        assert set(row['opponent_sequences']) == {opponents[2]}
        for case in scenarios.values():
            assert case['net_value'] == pytest.approx(case['win_value'] - case['risk_cost'] - case['rival_self_draw_cost'])
            assert case['win_value'] == pytest.approx(case['ron_win_value'] + case['self_draw_win_value'])
            assert 0 <= case['self_draw_chance'] + case['ron_chance'] <= 1
    board['remaining_tiles'] = 45
    assert horizon.compare(board, hand, len(board['melds']), [13, 19],
                           monotonic() + 4, wall_range=(45, 47)) == report


def test_wall_draw_and_release_mass():
    stock = [1, 2, 4, 3, 2, 3, 3, 1] + [0] * 19
    holds = {s: [0.5 + (c + s) % 4 for c in range(27)] for s in (0, 2, 3)}
    capacity = {0: 4, 2: 4, 3: 1}
    draw, releases = horizon._source_weights(stock, holds, capacity, 10, True)
    assert sum(draw) == pytest.approx(1)
    assert all(0 < sum(p) < 1 for p in releases.values())
    for c, n in enumerate(stock):
        assert 0 <= 10 * draw[c] <= n + 1e-7
        assert all(0 <= p[c] <= draw[c] for p in releases.values())


def test_verified_exact_wall_counts_retired_self_drawn_tiles(board):
    retired = [seat for seat in range(4) if seat != board['my_index']][:2]
    board['won_players'] = retired
    hand = [tile_code(t) for t in board['hand']]
    result = horizon.compare(board, hand, len(board['melds']), [13, 19],
                             monotonic() + 4, wall_range=(45, 45))
    assert result['complete'] and result['wall_tiles'] == 45 and result['active_payers'] == 1
    expected = {'45:' + '-'.join(map(str, retired)) + ':' + name for name in horizon.SCENARIOS}
    for row in result['candidates'].values():
        assert set(row['scenario_details']) == expected
        assert row['net_value'] == next(value['net_value'] for key, value in
                                         row['scenario_details'].items() if key.endswith(':retention'))
    impossible = horizon.compare(board, hand, len(board['melds']), [13, 19],
                                 monotonic() + 4, wall_range=(44, 45))
    assert not impossible['complete']


def test_seat_specific_history_changes_return_with_same_physical_stock(board):
    before = compare(board, [13, 19])
    visible = visible_counts(board)
    history = board['discards']
    tile = history['3'].pop()  # The unclaimed 3-bamboo moves to a different seat's history.
    assert tile_code(tile) == 20
    history['0'].append(tile)
    assert visible_counts(board) == visible
    after = compare(board, [13, 19])
    assert before['complete'] and after['complete']
    assert before['candidates'][13]['net_value'] != after['candidates'][13]['net_value']

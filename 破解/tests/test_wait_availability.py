from copy import deepcopy
from pathlib import Path

import pytest

from live_advice.wait_availability import assess, describe


def tile(code):
    return {'suit': code // 9, 'rank': code % 9 + 1}


def discard(state, seat, code):
    state['river'].append(tile(code))
    state['discards'][str(seat)].append(tile(code))


@pytest.fixture
def state(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    for folder in ('engine', 'srv'):
        monkeypatch.syspath_prepend(str(root / folder))
    state = dict(hand=list(map(tile, [*range(9), *range(18, 23)])),
                 melds=[], opponent_melds={}, river=[], discards={str(s): [] for s in range(4)},
                 my_index=0, present_seats=[0, 1, 2, 3], won_players=[], is_my_turn=True,
                 game_over=False, dingque_suit=2, dingque_suits=dict(enumerate((2, 0, 2, 2))))
    for code in (10, 11, 12):  # 2-, 3-, and 4-dots, three visible copies each
        for seat in (1, 2, 3):
            discard(state, seat, code)
    return state


def test_three_of_each_caps_one_sequence_and_does_not_assign_it_to_a_seat(state):
    report = describe(state, [11, 11])
    row = report['tiles'][11]
    assert report['verified'] and row['unseen'] == 1 and row['river_seen'] == 3
    assert row['max_sequences']['234筒'] == 1 and '最多1组' in row['text']
    assert 0 < row['wall_expected'] < 1
    assert row['wall_expected'] == pytest.approx(report['wall_tiles'] * row['self_draw'])
    assert row['release'] == pytest.approx(sum(row['release_by_seat'].values()))
    discard(state, 1, 10)
    assert assess(state, [11])[11]['max_sequences']['234筒'] == 0
    state['hand'][0] = tile(11)  # last copy in our own hand
    dead = assess(state, [11])[11]
    assert dead['unseen'] == dead['self_draw'] == dead['release'] == dead['wall_expected'] == 0


def test_late_unseen_has_less_wall_inventory_and_hidden_inputs_do_not_change_it(state):
    early = assess(state, [13])[13]
    for c in range(27):
        if c in (10, 11, 12, 13):
            continue
        for s in (1, 2):
            discard(state, s, c)
        if len(state['river']) >= 35:
            break
    before = deepcopy(state)
    late = assess(state, [13])[13]
    assert state == before
    assert late['unseen'] == early['unseen'] == 4 and late['river_seen'] == 0
    assert 0 < late['wall_expected'] < early['wall_expected'] < 4
    assert '后期牌河仍未露面' in late['text']
    state.update(allies_hands={'1': [tile(13)] * 4}, wall=[13], future_draws=[13], outcome=100)
    assert assess(state, [13])[13] == late


def test_notes_distinguish_a_held_run_from_separate_remaining_copies(state):
    text = assess(state, [11])[11]['public_text']
    assert '若同一家握有234筒，3筒较难等到他打出' in text
    # One outer card is in our hand, so 234 cannot be concealed elsewhere.
    state['hand'][0] = tile(10)
    assert '若同一家握有234筒' not in assess(state, [11])[11]['public_text']
    # A declared lack or four shown sets rules out use in a concealed run.
    state['hand'][0] = tile(0)
    state['dingque_suits'] = dict(enumerate((2,1,1,1)))
    assert '若同一家握有234筒' not in assess(state, [11])[11]['public_text']


def test_last_copy_with_all_possible_runs_broken_may_still_be_a_pair_wait(state):
    # Four visible 4 and 6 dots, three visible 5 dots. Only one 5 remains.
    discard(state, 2, 12)
    for _ in range(4):
        discard(state, 1, 14)
    for _ in range(3):
        discard(state, 3, 13)
    text = assess(state,[13])[13]['public_text']
    assert '未见牌凑不出任何含5筒的顺子' in text and '仍可能留作将牌' in text
    # A player could still hold 567, even when 456 is blocked by the exhausted 4.
    state['river'].remove(tile(14))
    state['discards']['1'].remove(tile(14))
    assert '凑不出任何' not in assess(state,[13])[13]['public_text']


def test_three_of_each_in_river_and_an_actual_wait_exclude_a_hidden_middle_run(state):
    from mj_engine import is_hu

    # 123 456 789 characters, 77 dots and 12 dots. Three dots completes 123 dots.
    rest = [*range(9),15,15,9,10]
    assert is_hu(rest+[11],0)
    state['hand'] = [tile(c) for c in [*rest,17]]
    row = assess(state,[11])[11]
    assert row['unseen'] == 1 and row['max_sequences']['234筒'] == 0
    assert '本家手里有2筒，对手暗手凑不成234筒' in row['public_text']
    assert '若同一家握有234筒' not in row['public_text']


def test_incomplete_seats_or_exit_keeps_only_inventory(state):
    state.update(won_players=[1], remaining_tiles=12)
    report = describe(state, [11, 13])
    assert report['inventory_verified'] and not report['verified']
    assert report['tiles'][11]['max_sequences']['234筒'] == 1
    row = report['tiles'][13]
    assert row['wall_expected'] is None and row['self_draw'] is None and row['release'] is None
    assert not row['release_by_seat'] and '后期牌河仍未露面' in row['text']
    state['river'].extend([tile(11)] * 2)
    assert not describe(state, [11])['tiles']


def test_two_companions_can_still_be_held_when_the_wait_tile_is_exhausted(state):
    discard(state, 1, 11)
    state.update(won_players=[1], dingque_suits={'0': 2, '1': 0, '2': 1})
    row = assess(state, [11])[11]
    sequence = row['sequences']['234筒']
    assert row['unseen'] == sequence['max_complete'] == 0
    assert sequence['companion_codes'] == [10, 12] and sequence['companion_unseen'] == [1, 1]
    assert sequence['companions_possible'] and sequence['possible_seats'] == [3]
    assert sequence['uncertain_seats'] == [3] and '可能留24筒搭子' in row['text']
    state['opponent_melds']['3'] = [{'type': 'peng', 'tiles': [tile(c)] * 3} for c in range(20, 24)]
    row = assess(state, [11])[11]
    assert row['sequences']['234筒']['possible_seats'] == [] and '可能留24筒搭子' not in row['text']


def test_response_requires_an_identifiable_public_discard_and_correct_capacity(state):
    # Same public inventory after a known opponent discard with a thirteen-tile hand.
    state['hand'].pop()
    state['is_my_turn'] = False
    discard(state, 3, 13)
    assert not describe(state, [11])['verified']  # an idle frame can follow somebody else's draw
    state['pending_tile'] = tile(13)
    report = describe(state, [11])
    assert report['verified'] and report['wall_tiles'] == 46
    state['pending_tile'] = tile(14)
    assert not describe(state, [11])['verified']
    state['pending_tile'] = tile(13)
    state['hand_sizes'] = {'1': 14}
    assert not describe(state, [11])['verified']


def test_remaining_draws_end_before_our_next_turn(state):
    from collections import Counter
    from srv.tile_state import tile_code

    known = Counter(tile_code(t) for t in state['hand'] + state['river'])
    for code in range(27):
        for _ in range(4 - known[code]):
            if len(state['river']) < 53:
                discard(state, 1, code)
    report = describe(state, range(27))
    assert report['verified'] and report['wall_tiles'] == 2
    rows = report['tiles'].values()
    assert all(row['self_draw'] == 0 and set(row['release_by_seat']) == {1, 2} for row in rows)
    assert sum(row['wall_expected'] for row in rows) == pytest.approx(2)

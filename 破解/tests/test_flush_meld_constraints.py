"""Flush clues cannot override public meld tiles or declared lack suits."""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import infer as I
import strategy_value as S

CASES = json.loads((ROOT / 'tests/fixtures/flush_conflict_cases.json').read_text(encoding='utf8'))
CONFLICTS = [case for case in CASES if case['expected_main_suit'] is None]
LEGAL = [case for case in CASES if case['expected_main_suit'] is not None]


def meld(code, n=3):
    return {'type': 'gang' if n == 4 else 'peng',
            'tiles': [{'suit': code // 9, 'rank': code % 9 + 1} for _ in range(n)]}


def state(groups=(), river=(), dq=1):
    return {'my_index': 0, 'hand': [], 'remaining_tiles': 20,
            'opponent_melds': {'3': list(groups)},
            'discards': {'3': [{'suit': c // 9, 'rank': c % 9 + 1} for c in river]},
            'dingque_suits': {'3': dq}}


@pytest.mark.parametrize('case', CONFLICTS, ids=lambda case: case['ts'][-8:])
def test_real_public_meld_conflicts_remove_flush_bias_without_erasing_threat(case):
    s = copy.deepcopy(case['body']['state'])
    original = copy.deepcopy(s)
    seat, me = case['seat'], s['my_index']
    p = I.infer_all(s, me)[seat]
    assert p['main_suit'] is None
    assert p['main_conf'] == 0
    assert not any('清一色' in note for note in p['notes'])
    assert I.threat_summary(s, me)['profiles'][seat]['main_suit'] is None
    assert p['tenpai_prob'] > 0
    weights = dict(p['waits'])
    # The public melds disprove a flush, not an ordinary mixed-suit win.
    assert all(weights[c] > 0 for c in range(27) if c // 9 != p['dingque'])
    assert p['safe_tiles'] == list(range(9, 18))  # P3 lacks tong in all four requests.
    risks = I.deal_in_risk(s, me)
    assert risks[1] > 0 and risks[23] > 0
    assert s == original


@pytest.mark.parametrize('case', LEGAL, ids=lambda case: case['ts'][-8:])
def test_real_same_suit_melds_keep_flush_tendency_and_off_suit_risk(case):
    s = case['body']['state']
    seat, me = case['seat'], s['my_index']
    p = I.infer_all(s, me)[seat]
    assert p['main_suit'] == case['expected_main_suit']
    assert 0.4 <= p['main_conf'] < 1  # Even three melds leave hidden tiles unknown.
    assert any(note.startswith('疑做') for note in p['notes'])
    other_suit = ({0, 1, 2} - {p['main_suit'], p['dingque']}).pop()
    code = other_suit * 9 + 4
    assert dict(p['waits'])[code] > 0
    assert code not in p['safe_tiles']
    _, detail = S.loss_pressure(s, me, [code], I.infer_all(s, me))
    assert detail[code][seat]['pressure'] > 0


@pytest.mark.parametrize('groups', [
    [meld(0), meld(18)],
    [meld(0), meld(18), meld(21)],  # A 2:1 majority cannot override the other suit.
    [meld(0, 4), meld(18), meld(21), meld(24)],
])
def test_mixed_melds_never_indicate_flush_even_with_a_majority(groups):
    p = I.seat_profile(state(groups, [0, 1, 2, 3, 9, 10]), 3, 0)
    assert (p['main_suit'], p['main_conf']) == (None, 0)


def test_every_public_tile_constrains_flush_not_only_first_tile_of_meld():
    mixed_group = meld(0)
    mixed_group['tiles'][-1] = {'suit': 2, 'rank': 1}
    p = I.seat_profile(state([mixed_group, meld(0)]), 3, 0)
    assert (p['main_suit'], p['main_conf']) == (None, 0)


@pytest.mark.parametrize('groups', [[meld(18), meld(21)], [meld(18), meld(21), meld(24)]])
def test_declared_lack_suit_is_hard_excluded_from_flush_profile(groups):
    p = I.seat_profile(state(groups, dq=2), 3, 0)
    assert (p['main_suit'], p['main_conf']) == (None, 0)


@pytest.mark.parametrize('groups, expected', [
    ([], 2),
    ([meld(18)], 2),
    ([meld(0)], None),
])
def test_river_only_clue_survives_only_when_compatible_with_public_meld(groups, expected):
    p = I.seat_profile(state(groups, [0, 1, 2, 3, 9, 10]), 3, 0)
    assert p['main_suit'] == expected
    assert p['main_conf'] == (0 if expected is None else 0.45)


def test_one_same_suit_meld_alone_does_not_create_a_flush_claim():
    p = I.seat_profile(state([meld(18)]), 3, 0)
    assert (p['main_suit'], p['main_conf']) == (None, 0)


def test_conflicting_seat_does_not_suppress_another_opponents_flush_risk():
    s = state([meld(0), meld(18)], [0, 1, 2, 3, 9, 10])
    s['opponent_melds']['2'] = [meld(3), meld(6, 4)]
    s['dingque_suits']['2'] = 2
    profiles = I.infer_all(s, 0)
    assert (profiles[3]['main_suit'], profiles[3]['main_conf']) == (None, 0)
    assert profiles[2]['main_suit'] == 0
    assert profiles[2]['main_conf'] == 0.55
    pressure, detail = S.loss_pressure(s, 0, [1], profiles)
    assert detail[1][2]['severity_breakdown']['flush_evidence_weight'] == 0.55
    assert detail[1][2]['pressure'] > 0
    assert detail[1][3]['pressure'] > 0
    assert pressure[1] > detail[1][2]['pressure']

import copy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import infer as I


def tile(rank, suit=0): return {'suit': suit, 'rank': rank}


def state(river=None):
    return {'my_index': 0, 'hand': [tile(5)], 'melds': [], 'opponent_melds': {},
            'river': list(river or []), 'discards': {'1': list(river or [])},
            'dingque_suits': {'1': 2}, 'remaining_tiles': 30}


def details(s): return I.seat_profile(s, 1, 0)['sequence_evidence']


def test_three_historical_discards_are_not_claimed_as_held_tiles():
    s = state([tile(2), tile(3), tile(4)])
    old = copy.deepcopy(s); d = details(s); item = d['candidates']['4']
    assert d['recent_discards'] == ['2万', '3万', '4万']
    assert [x['sequence'] for x in item['possible']] == ['3-4-5万', '4-5-6万', '5-6-7万']
    assert '不能确定对手持有' in d['basis']
    assert s == old


def test_ui_threat_summary_preserves_same_explainable_evidence():
    s = state([tile(2), tile(3), tile(4)])
    evidence = I.threat_summary(s, 0)['profiles'][1]['sequence_evidence']
    assert evidence == details(s)


def test_uncalibrated_legacy_scores_are_not_labeled_real_probabilities():
    s = state([tile(1)]*5)
    s['opponent_melds']['1'] = [
        {'type':'peng', 'tiles':[tile(8)]*3}, {'type':'peng', 'tiles':[tile(9)]*3}]
    s['remaining_tiles'] = 10
    profile = I.seat_profile(s, 1, 0)
    text = ' '.join(profile['notes']) + ' ' + I.threat_summary(s, 0)['summary']
    assert '听牌概率' not in text and '%' not in text
    assert '听牌威胁评分' in text
    assert 'tenpai_prob' in profile and 'main_conf' in profile


def test_four_public_neighbor_copies_remove_only_affected_sequences():
    s = state([tile(4)]*4); item = details(s)['candidates']['4']
    assert [x['sequence'] for x in item['possible']] == ['5-6-7万']
    assert {x['sequence'] for x in item['excluded']} == {'3-4-5万','4-5-6万'}
    assert all('4万' in x['exhausted'] for x in item['excluded'])


def test_candidate_itself_can_be_played_when_all_four_are_public():
    s = state([tile(5)]*3); item = details(s)['candidates']['4']
    assert item['candidate_seen'] == 4
    assert len(item['possible']) == 3


def test_declared_lack_suit_excludes_sequence_but_not_a_hidden_hand_claim():
    s = state(); s['dingque_suits']['1'] = 0
    item = details(s)['candidates']['4']
    assert item['lack_excluded'] is True and item['possible'] == []


def test_new_public_discard_updates_the_remaining_companion_count():
    s = state([tile(4)]*3); before = details(s)['candidates']['4']
    assert len(before['possible']) == 3
    s['river'].append(tile(4)); s['discards']['1'].append(tile(4))
    after = details(s)['candidates']['4']
    assert len(after['possible']) == 1


def test_three_nearby_discard_types_do_not_make_candidate_almost_safe():
    # River types are historical behavior, not proof that opponents have no
    # remaining copies or currently reject all nearby sequences.
    with_river = dict(I._waits_estimate(1, [1,2,3], [], 2, {}, 0, .5, None, None))
    no_river = dict(I._waits_estimate(1, [], [], 2, {}, 0, .5, None, None))
    assert with_river[4] > no_river[4] * .75


def test_no_viable_sequence_does_not_zero_overall_threat():
    s = state([tile(r) for r in (3,3,3,3,4,4,4,4,6,6,6,6)])
    item = details(s)['candidates']['4']
    assert item['possible'] == []
    assert '对子' in details(s)['basis']
    assert I.deal_in_risk(s, 0, candidates=[4])[4] > 0


def test_last_candidate_copy_does_not_reduce_a_possible_sequence():
    assert I._candidate_inventory_factor(4, {4: 4}) == 1.0
    assert I._candidate_inventory_factor(4, {4: 0}) == 1.0


def test_no_possible_sequence_still_retains_nonzero_pair_risk():
    walls = {2: 4, 3: 4, 5: 4, 4: 4}
    assert I._candidate_inventory_factor(4, walls) == .25
    weights = dict(I._waits_estimate(1, [], [], 2, walls, 0, .5, None, None))
    assert weights[4] > 0
    lack_weights = dict(I._waits_estimate(1, [], [], 0, walls, 0, .5, None, None))
    assert 4 not in lack_weights


def test_four_complete_melds_rule_out_sequence_but_preserve_pair_risk():
    s = state(); s['dingque_suits']['1'] = 2
    groups = [{'type':'peng', 'tiles':[tile(r, 1)]*3} for r in (1,2,8)]
    groups += [{'type':'gang', 'tiles':[tile(9, 1)]*4}]
    s['opponent_melds']['1'] = groups
    s['river'] = [tile(5)]*3
    profile = I.seat_profile(s, 1, 0)
    item = profile['sequence_evidence']['candidates']['4']
    assert profile['n_melds'] == 4 and profile['n_hand'] == 1
    assert item['possible'] == [] and item['four_meld_excluded'] is True
    assert all('四组副露' in row['reason'] for row in item['excluded'])
    assert I.deal_in_risk(s, 0, candidates=[4])[4] > 0
    assert I._candidate_inventory_factor(4, {4: 4}, sequence_allowed=False) == .25


def test_three_or_incomplete_melds_do_not_rule_out_possible_sequences():
    s = state(); three = [{'type':'peng', 'tiles':[tile(r,1)]*3} for r in (1,2,8)]
    s['opponent_melds']['1'] = three
    assert details(s)['candidates']['4']['possible']
    s['opponent_melds']['1'] = three + [{'type':'peng', 'tiles':[]}]
    candidate = details(s)['candidates']['4']
    assert candidate['possible'] and candidate['four_meld_excluded'] is False


def test_four_meld_exclusion_affects_weight_without_zeroing_it():
    melds = [{'type':'peng','tiles':[r]*3} for r in (9,10,16)] + [{'type':'gang','tiles':[17]*4}]
    visible = {4:4}
    with_four = dict(I._waits_estimate(1, [], melds, 2, visible, 4, .5, None, None))
    with_three = dict(I._waits_estimate(1, [], melds[:3], 2, visible, 3, .5, None, None))
    assert 0 < with_four[4] < with_three[4]

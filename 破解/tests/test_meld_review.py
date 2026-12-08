from copy import deepcopy
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C
from live_advice import meld_review


def case(offer=10):
    hand = [0, 0, 0, 1, 2, 4, 5, 6, 10, 10, 10, 12, 12]
    tile = C.V.tile(offer)
    state = dict(my_index=0, hand=[C.V.tile(c) for c in hand], melds=[], opponent_melds={},
                 river=[tile], discards={'3':[tile]}, dingque_suit=2, is_my_turn=False,
                 dingque_suits={str(i):2 for i in range(4)}, game_over=False, won_players=[],
                 remaining_tiles=55, present_seats=[0, 1, 2, 3], pending_tile=tile,
                 room_options={'byFengDing':5, 'byZiMoJiaBei':2, 'byMenQingZhongZhang':1})
    body = dict(ruleset='sichuan', available=['peng', 'guo'], state=state)
    return body, dict(action_type='peng', tile_label=C.label_of(offer),
                      analysis={'explanation':'原建议碰牌', 'call_pattern_cost':{}})


def test_pass_when_all_live_post_call_waits_lose_source_weighted_value():
    body, response = case()
    original = deepcopy((body, response))
    out = meld_review.review(body, response, C)
    assert original == (body, response)
    assert out['action_type'] == 'guo' and 'tile_label' not in out
    metrics = out['analysis']['meld_review']
    passing = metrics['passing']
    assert set(metrics['after_peng']) == {C.label_of(10), C.label_of(12)}
    assert passing['waits'][C.label_of(0)]['fan'] == 4
    assert all(meld_review._pass_dominates(passing, line) for line in metrics['after_peng'].values())
    assert all(line['discard_pressure'] > 0 for line in metrics['after_peng'].values())
    assert metrics['changed'] and 'call_pattern_cost' not in out['analysis']
    assert '原建议碰牌' not in out['analysis']['explanation']
    assert '即时点炮' in out['analysis']['explanation']


def test_call_preserved_when_at_least_one_wait_tradeoff_is_open():
    body, response = case(12)
    out = meld_review.review(body, response, C)
    comparison = out['analysis']['meld_review']
    assert out['action_type'] == 'peng' and not comparison['changed']
    assert any(not meld_review._pass_dominates(comparison['passing'], line)
               for line in comparison['after_peng'].values())


def test_immediate_ready_call_not_downgraded_for_nonready_pass():
    body, response = case(0)
    body['state']['hand'][0] = C.V.tile(4)
    out = meld_review.review(body, response, C)
    comparison = out['analysis']['meld_review']
    assert not comparison['passing']['waits'] and comparison['after_peng']
    assert out['action_type'] == 'peng'


def test_pass_alias_and_four_visible_copies_remain_unavailable():
    body, response = case()
    body['available'] = ['peng', 'pass']
    out = meld_review.review(body, response, C)
    assert out['action_type'] == 'pass'
    comparison = out['analysis']['meld_review']
    all_rows = [comparison['passing'], *comparison['after_peng'].values()]
    assert all(C.label_of(10) not in row['waits'] for row in all_rows)


@pytest.mark.parametrize('mutate', [
    lambda b, r: b.update(manual_plan={'mode':'seven_pairs'}),
    lambda b, r: b.update(use_rl=True),
    lambda b, r: r.update(action_type='discard'),
    lambda b, r: r.update(action_type='hu'),
    lambda b, r: b['state'].update(pending_actions=['gang']),
    lambda b, r: b['state'].update(actions=['hu']),
    lambda b, r: b['state'].update(is_my_turn=True),
    lambda b, r: b['state'].update(won_players=[0]),
    lambda b, r: b['state'].update(pending_tile=C.V.tile(0)),
    lambda b, r: b['state']['river'].append(b['state']['pending_tile']),
])
def test_ineligible_actions_or_incomplete_inventory_preserve_original(mutate):
    body, response = case()
    mutate(body, response)
    assert meld_review.review(body, response, C) is response


def test_missing_settlement_rule_keeps_original_call():
    body, response = case()
    body['state']['room_options'].pop('byZiMoJiaBei')
    out = meld_review.review(body, response, C)
    assert out['action_type'] == 'peng'
    assert not out['analysis']['meld_review']['changed']


def test_public_board_incomplete_for_probability_still_explains_legal_lines():
    body, response = case()
    body['state']['won_players'] = [2]
    out = meld_review.review(body, response, C)
    comparison = out['analysis']['meld_review']
    assert out['action_type'] == 'peng' and comparison['scope'] == 'structural'
    assert comparison['example_discard'] in comparison['after_peng']
    assert comparison['lost_eligibility']
    assert 'draw_access' not in comparison['passing']


def test_risk_penalty_off_still_compares_attacking_values():
    body, response = case()
    body['disable_risk_penalty'] = True
    body['state'].update(pending_tile=None, pending_actions=[])
    out = meld_review.review(body, response, C)
    assert out['action_type'] == 'guo'
    assert out['analysis']['meld_review']['scope'] == 'fixed_ready'


def test_clearing_lack_uses_only_legal_discards_and_explains_next_risk():
    body, response = case()
    body['state']['hand'][:2] = [C.V.tile(23), C.V.tile(25)]
    out = meld_review.review(body, response, C)
    comparison = out['analysis']['meld_review']
    assert comparison['scope'] == 'structural'
    assert set(comparison['after_peng']) == {C.label_of(23), C.label_of(25)}
    example = comparison['after_peng'][comparison['example_discard']]
    assert example['lack_count'] == 1 and not example['waits']
    assert example['discard_pressure'] >= 0
    assert not comparison['changed']


def test_real_pung_of_six_bamboo_loses_distance_and_keeps_original_action():
    # Public state from the November 17 00:20:51 offer, line 509 of the native log.
    offer=23
    body,response=case(offer)
    tile=C.V.tile
    body['state'].update(my_index=3,hand=[tile(c) for c in [4,8,19,20,20,23,23,24,9,12,12,13,16]],
                         discards={'2':[tile(offer)]},river=[tile(offer)],dingque_suit=0,
                         dingque_suits={'0':0,'1':1,'2':2,'3':0})
    stale='清缺后结构向听5→4，改善牌60张'
    cash={'status':'not_applicable'}
    response.update(reason=stale,analysis=dict(explanation=stale,note=stale,own_turn_cash_status=cash,
        call_comparison={'planned_discard':C.label_of(4),'projected_shanten_before':5,'projected_shanten_after':4},
        call_pattern_cost={'menqing_lost':True,'shanten_before':5,'shanten_after':4}))
    original=deepcopy((body,response))
    out=meld_review.review(body,response,C);a=out['analysis'];v=a['meld_review'];c=a['call_comparison']
    assert original==(body,response)
    assert out['action_type']=='peng' and out['tile_label']==C.label_of(23) and not v['changed']
    assert cash==a['own_turn_cash_status'] and a['call_pattern_cost']['menqing_lost']
    assert a['call_pattern_cost']['shanten_before']==3
    assert (c['projected_shanten_before'],c['projected_shanten_after'])==(3,4)
    assert (c['projected_outs_before'],c['projected_outs_after'])==(15,60)
    assert v['passing']['minimum_acquisitions']==4 and v['after_peng'][C.label_of(4)]['minimum_acquisitions']==5
    assert v['example_discard']==C.label_of(4) and v['after_peng'][C.label_of(8)]['shanten']==4
    for text in (out['reason'],a['note'],a['explanation']):
        assert '5→4' not in text and '还需进4张（3向听）' in text and '还需进5张（4向听）' in text
        assert '门清' in text and '七对' in text and '即时点炮' in text


def test_no_forced_lack_keeps_preexisting_fixed_ready_explanation():
    body,response=case(12)
    result=meld_review.review(body,response,C)
    assert result['analysis']['meld_review']['scope']=='fixed_ready'
    assert 'progress_basis' not in result['analysis']['meld_review']


def test_first_pung_separates_lack_clearance_from_unchanged_completion_distance():
    body, response = case(9)
    tile = C.V.tile
    body['state'].update(
        hand=[tile(c) for c in [1, 3, 7, 7, 21, 21, 22, 26, 9, 9, 13, 16, 17]],
        river=[tile(c) for c in [15, 6, 12, 6, 3, 4, 9]],
        dingque_suit=0, dingque_suits={'0':0,'1':1,'2':2,'3':0})
    result = meld_review.review(body, response, C)
    assert result['action_type'] == 'peng'
    display = result['analysis']['explanation']
    assert '缺门牌从4张减至3张' in display
    assert '碰和过都还需进5张（4向听）' in display
    assert '公开未见改善牌从15张增至45张' in display
    assert '对手仍可能留用' in display

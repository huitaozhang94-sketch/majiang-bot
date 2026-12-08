import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider
from live_advice.river_policy import review_discard


def case():
    row = json.loads((ROOT/'tests/fixtures/direct_flush_20261118.json').read_text('utf8'))
    return row['body'], row['response']


def compare(state, hand, melds, candidates, deadline):
    assert 13 in candidates and 19 in candidates
    return dict(complete=True, candidates={
        tile: dict(net_value=4.0 if tile == 13 else 0.5, win_value=6.0 if tile == 13 else 2.5,
                   risk_cost=2.0, self_draw_chance=0.1, ron_chance=0.02,
                   scenario_net=dict.fromkeys(('neutral','retention','higher_loss'), 4.0 if tile == 13 else 0.5))
        for tile in candidates})


def test_ranking_uses_bound_room_final_incumbent_and_rebuilds_display(monkeypatch):
    body, response = case()
    original = copy.deepcopy((body, response))
    monkeypatch.setattr(decider.RR,'bind',lambda b: dict(b,state=dict(b['state'],test_bound=True)))
    monkeypatch.setattr(decider.RR,'clear_multiplier',lambda s: 16 if s.get('test_bound') else None)
    def check_bound(state,*args):
        assert state['test_bound']
        return compare(state,*args)
    result = review_discard(body, response, decider, check_bound)
    assert result['tile_label'] == 'Tile(tong,5)'
    assert result['analysis']['river_horizon']['baseline'] == 'Tile(tiao,2)'
    assert result['analysis']['river_horizon']['changed'] is True
    assert result['tile_label'] in result['analysis']['tile_analysis']
    assert '5筒' in result['analysis']['explanation']
    assert (body, response) == original


def test_missing_candidate_or_timeout_cannot_choose_a_discard():
    body, response = case()
    def incomplete(*args):
        return dict(complete=True, candidates={13:dict(net_value=100,win_value=100,risk_cost=0)})
    for comparison in (incomplete, lambda *args: dict(complete=False,reason='deadline')):
        result = review_discard(body, response, decider, comparison)
        assert result['tile_label'] == response['tile_label']
        assert result['analysis']['river_horizon']['complete'] is False


def test_human_route_or_a_live_offer_does_not_enter_discard_ranking():
    body, response = case()
    def forbidden(*args):
        raise AssertionError('ineligible decision reached ranking')
    for extra in ({'manual_plan':{'mode':'flush','suit':2}}, {'available':['discard','hu']},
                  {'use_rl':True}):
        assert review_discard(dict(body, **extra),response,decider,forbidden) is response


def test_model_disagreement_keeps_original_discard():
    body, response = case()
    def disagreement(*args):
        values = compare(*args)
        values['candidates'][13]['scenario_net']['higher_loss'] = -1
        return values
    result = review_discard(body,response,decider,disagreement)
    assert result['tile_label'] == response['tile_label']
    assert result['analysis']['river_horizon']['complete']
    assert not result['analysis']['river_horizon']['changed']


def test_explanation_separates_ron_and_self_draw_and_names_excluded_payment():
    body, response = case()

    def detailed(*args):
        values = compare(*args)
        values['rival_self_draw_modeled'] = False
        for row in values['candidates'].values():
            row.update(ron_win_value=.75, self_draw_win_value=row['win_value']-.75)
        return values

    result = review_discard(body, response, decider, detailed)
    text = result['analysis']['explanation']
    assert '接炮收入 0.75' in text and '自摸收入 ' in text
    assert '未计付他家自摸' in text

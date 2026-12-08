import copy
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
from live_advice import evening_room_scoring, profit_route_policy as policy
from training import profit_route_experiment
from training.evening_room_environment import EveningRoomEnvironment


@pytest.fixture
def decision(monkeypatch):
    rules = evening_room_scoring.make_adapter(C.RR)
    monkeypatch.setattr(C, 'RR', rules)
    hand = [0, 0, 2, 2, 5, 5, 8, 8, 9, 10, 12, 13, 15, 16]
    state = dict(hand=[C.V.tile(c) for c in hand], melds=[], my_index=0, is_my_turn=True,
                 current_player=0, stage='discard', pending_actions=[], game_over=False,
                 present_seats=[0, 1, 2, 3], won_players=[], remaining_tiles=55,
                 dingque_suit=2, dingque_suits={'0':2, '1':0, '2':2, '3':1},
                 room_options=EveningRoomEnvironment(0)._known_room_options(),
                 river=[], discards={}, opponent_melds={})
    body = dict(state=state, room='different-id-same-rules', ruleset='sichuan',
                manual_plan=dict(mode='auto', suit=None, scope_id='round', generation=7),
                big_hand=dict(level=1, step_penalty=.6, min_draws=6), overrides={},
                available=['discard'], manual_hu=True, disable_risk_penalty=True,
                use_rl=False, use_mabao=False, cooperative=False, coop_huanpai=False)
    source = C._discard_resp(0, hand, 0, state=state)
    source['analysis'].update(route_cn='旧路线', value_chase=True,
                              explanation='旧弃牌说明', rl={'used':False})
    return body, source


def test_freeze_and_response_parity(decision):
    body, source = decision
    assert hashlib.sha256(Path(profit_route_experiment.__file__).read_bytes()).hexdigest() == (
        'c07d2d0584c13138402fc58b9054c4230da427f7d4923f4f37ce41384fb1d36d')
    initial = copy.deepcopy(decision)
    selected, frozen = profit_route_experiment.choose(body, source, 'ambitious')
    assert frozen['changed'] and selected == C.label_of(9)
    result = policy.review(body, source, C)
    assert result['tile_label'] == selected
    analysis = result['analysis']
    assert analysis['profit_route']['best'] == frozen['best']
    assert analysis['profit_route']['baseline'] == frozen['baseline']
    assert list(analysis['tile_analysis']) == [selected]
    assert analysis['shanten'] == frozen['best']['shanten']
    assert analysis['chance_analysis']['selected']['label'] == selected
    assert analysis['chance_analysis']['alternative']['label'] == source['tile_label']
    assert analysis['wait_inventory']['status'] == 'not_ready'
    assert '七对' in result['reason'] and '1筒' in analysis['explanation']
    assert '1万' in analysis['explanation'] and '风险' in analysis['explanation']
    assert analysis['route_cn'] == '七对' and '旧' not in analysis['explanation']
    assert analysis['rl'] == {'used':False} and 'value_chase' not in analysis
    assert decision == initial


def test_panel_comparison_preserves_the_automatic_tile_and_its_analysis(decision):
    body, source = decision
    original = copy.deepcopy(source)
    result = policy.compare_for_panel(body, source, C)
    assert source == original
    assert result['tile_label'] == source['tile_label']
    assert {k:v for k,v in result.items() if k != 'analysis'} == {
        k:v for k,v in source.items() if k != 'analysis'}
    assert result['analysis']['tile_analysis'] == source['analysis']['tile_analysis']
    detail = result['analysis']['profit_route']
    assert detail['mode'] == 'advice_only' and not detail['applied'] and not detail['changed']
    assert detail['selected'] == source['tile_label'] == detail['baseline']['tile']
    assert detail['alternative'] == C.label_of(9) == detail['best']['tile']
    assert '人工备选' in result['analysis']['explanation']
    manual = dict(body, manual_plan=dict(mode='flush', suit=0))
    assert policy.compare_for_panel(manual, source, C) is source


@pytest.mark.parametrize('change', [
    {'available':['discard', action]} for action in ('hu','zimo','tang','peng','gang','guo')
] + [
    {'available':['huanpai']}, {'manual_plan':{'mode':'flush','suit':0}},
    {'manual_plan':{}}, {'manual_plan':{'mode':'auto','suit':0}},
    {'manual_hu':False}, {'ruleset':'unknown'}, {'disable_risk_penalty':False},
    {'use_rl':True}, {'use_mabao':True}, {'cooperative':True}, {'coop_huanpai':True},
    {'overrides':{'route':'flush'}}, {'big_hand':{'level':2,'step_penalty':.6,'min_draws':6}},
    {'big_hand':{'level':True,'step_penalty':.6,'min_draws':6}}, {'auto_play':False},
])
def test_manual_and_control_boundaries(decision, change, monkeypatch):
    body, source = decision
    def forbidden(*args):
        pytest.fail('out-of-scope decision entered frozen ranking')
    monkeypatch.setattr(profit_route_experiment, 'choose', forbidden)
    assert policy.review(dict(body, **change), source, C) is source


def test_incomplete_controls_and_rules_never_override(decision):
    body, source = decision
    for key in ('manual_plan', 'manual_hu', 'use_rl', 'coop_huanpai', 'big_hand', 'overrides'):
        assert policy.review({k:v for k,v in body.items() if k != key}, source, C) is source
    options = dict(body['state']['room_options'])
    options.pop('byChaHuaZhuXianZhi')
    for rules in (options, {}, dict(options, byChaHuaZhuXianZhi=0)):
        state = dict(body['state'], room_options=rules, **{C.RR.KEY:evening_room_scoring.PROFILE})
        assert policy.review(dict(body,state=state), source, C) is source


@pytest.mark.parametrize('change', [
    {'is_my_turn':False}, {'game_over':True}, {'won_players':[0]}, {'won_players':[1,1]},
    {'pending_actions':['gang']}, {'pending':['peng']}, {'actions':['hu']},
    {'pending_tile':{'suit':0,'rank':5}}, {'win_offer':{'tile':1}},
    {'current_player':1}, {'stage':'response'}, {'remaining_tiles':5},
    {'present_seats':[0,1]}, {'dingque_suits':{'0':2}}, {'hand':[]},
    {'river':[{'suit':0,'rank':1}]*3}, {'discards':{'z':[]}}, {'opponent_melds':None},
])
def test_incomplete_board_and_offer_preserve_action(decision, change):
    body, source = decision
    assert policy.review(dict(body,state=dict(body['state'],**change)), source, C) is source


def test_ready_hands_and_existing_actions_are_preserved(decision):
    body, source = decision
    for action in ('hu','peng','gang','zimo','wait','guo'):
        incumbent = dict(source,action_type=action)
        assert policy.review(body,incumbent,C) is incumbent
    for patch in ({'own_turn_cash_status':{'status':'active'}}, {'shanten':0}):
        incumbent = dict(source,analysis=dict(source['analysis'],**patch))
        assert policy.review(body,incumbent,C) is incumbent
    hand = [0,1,2, 3,4,5, 6,7,8, 9,10,11, 12,15]
    state = dict(body['state'],hand=[C.V.tile(c) for c in hand])
    # Incumbent may be considering a retreat even when at least one discard keeps ready.
    assert policy.review(dict(body,state=state),source,C) is source


def test_cash_confirmation_is_distinct_from_cash_selection_and_reserved_discard(decision):
    body, source = decision
    old = dict(type='discard',tile=0)
    cash = dict(status='active',phase='own_turn',selected_action=old,baseline_action=old,
                legal_actions=[old,dict(type='discard',tile=9)])
    def incumbent_with_cash(settings):
        return dict(source,analysis=dict(source['analysis'],own_turn_cash_status=settings))
    confirmed = incumbent_with_cash(cash)
    result = policy.review(body,confirmed,C)
    assert result['tile_label'] == C.label_of(9)
    assert result['analysis']['own_turn_cash_status']['status'] == 'incumbent_reviewed'
    assert confirmed['analysis']['own_turn_cash_status'] == cash
    for change in ({'phase':'after_native_pass'}, {'baseline_action':{'type':'discard','tile':9}},
                   {'legal_actions':[old,{'type':'gang','tile':9}]}, {'legal_actions':[]},
                   {'selected_action':{'type':'discard','tile':9}}):
        incumbent = incumbent_with_cash(dict(cash,**change))
        assert policy.review(body,incumbent,C) is incumbent


def test_nov18_221859_public_frame_with_sparse_history_and_native_fields(decision):
    body, _ = decision
    hand = [18,20,23,25,26,26,10,11,11,12,13,14,15,17]
    state = dict(body['state'], hand=[C.V.tile(c) for c in hand], my_index=1, dingque_suit=0,
                 dingque_suits={'0':2,'1':0,'2':1,'3':1}, remaining_tiles=52, round_number=8,
                 river=[C.V.tile(c) for c in (18,9,9)], turn_counts={'2':1,'3':1,'0':1},
                 discards={k:[C.V.tile(c)] for k,c in [('2',18),('3',9),('0',9)]})
    del state['stage'], state['current_player']
    old = {'type':'discard','tile':17}
    source = C._discard_resp(17,hand,0,state=state)
    source['analysis']['own_turn_cash_status'] = dict(status='active',phase='own_turn',
        baseline_action=old,selected_action=old,legal_actions=[{'type':'discard','tile':c} for c in set(hand)])
    result = policy.review(dict(body,state=state),source,C)
    assert result['tile_label'] == C.label_of(11)
    assert result['analysis']['shanten'] == 1
    assert result['analysis']['profit_route']['baseline']['tile'] == C.label_of(17)

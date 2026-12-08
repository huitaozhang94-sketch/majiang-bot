from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
from live_advice import ron_outcome_advice as advice


@pytest.fixture(scope='module')
def recorded():
    rows = []
    with (ROOT/'srv/decide_log/decide_20261118.jsonl').open(encoding='utf8') as stream:
        for number, line in enumerate(stream, 1):
            if number in (2182, 2340):
                data = json.loads(line)
                data['body'].pop('device_id', None)
                rows.append((data['body'], data['response']))
            if number == 2340:
                break
    return rows


@pytest.fixture
def pair(recorded, monkeypatch):
    import decider
    import decision_value
    import room_rules
    from live_advice.evening_room_scoring import make_adapter
    rules = make_adapter(getattr(room_rules, 'legacy', room_rules))
    monkeypatch.setattr(decider, 'RR', rules)
    monkeypatch.setattr(decision_value, 'RR', rules)
    monkeypatch.setitem(sys.modules, 'room_rules', rules)
    return deepcopy(recorded)


def note(reply):
    return reply.get('analysis', {}).get('ron_outcome_estimate')


def test_real_device_free_native_api_and_generation_change(pair):
    opening, offer = pair
    assert advice.available()
    assert opening[0]['manual_plan']['generation'] != offer[0]['manual_plan']['generation']
    watcher = advice.FirstRonAdvice()
    pending = dict(opening[0], available=[])
    assert watcher.review(pending, {'action_type': 'wait'}) == {'action_type': 'wait'}
    assert watcher.review(*opening) is opening[1]
    old = deepcopy(offer[1])
    current = watcher.review(*offer)
    estimate = note(current)
    assert estimate['probabilities'] == pytest.approx(dict(unwon=.46589509, ron=.30805621, self_draw=.22604870))
    assert estimate['predicted_guo_minus_hu'] == pytest.approx(-3.41515118)
    assert estimate['human_confirmation_required'] is True and estimate['mode'] == 'scenario_only'
    payer = estimate['actual_payer_comparison']
    assert payer['human_confirmation_required'] is True and payer['mode'] == 'advice_only'
    assert set(payer['conditional_self_draw_payers']) == set(range(1,payer['current_payers']+1))
    assert sum(payer['conditional_self_draw_payers'].values()) == pytest.approx(1.)
    assert current['analysis']['explanation'].startswith(estimate['display_text'])
    assert '约收8倍底分' in current['analysis']['explanation'].splitlines()[0]
    assert current['action_type'] == old['action_type'] == 'hu'
    assert current['tile_label'] == old['tile_label']
    assert current['analysis']['win_cash_status'] == old['analysis']['win_cash_status']
    assert offer[1] == old
    assert watcher.review(offer[0], current) == current
    assert watcher.review(*offer) == current


@pytest.mark.parametrize('attribute', [
    'manual_hu', 'big_hand', 'manual_route', 'rules', 'room', 'round', 'device', 'scope',
    'weak_scope', 'bad_seat', 'game_over', 'already_won', 'response_wait', 'cash', 'tile',
    'payers', 'active', 'simulation_price', 'no_pass', 'confirmed_replacement', 'rob_kong',
    'gang_name', 'source_changed', 'denied_confirmation', 'cooperative_exchange',
])
def test_incompatible_first_opportunity_stays_native(pair, attribute):
    opening, (body, reply) = pair
    state = body['state']
    hu = reply['analysis']['hu_value']
    if attribute == 'weak_scope':
        opening[0]['manual_plan']['scope_id'] = body['manual_plan']['scope_id'] = '1'*32
    elif attribute == 'manual_hu': body['manual_hu'] = False
    elif attribute == 'big_hand': body['big_hand']['level'] = 2
    elif attribute == 'manual_route': body['manual_plan']['mode'] = 'straight'
    elif attribute == 'rules': state['room_options']['byFengDing'] = 4
    elif attribute == 'room': body['room'] = '999999'
    elif attribute == 'round': state['round_number'] += 1
    elif attribute == 'device': body['device_id'] = 'some-device'
    elif attribute == 'scope': body['manual_plan']['scope_id'] = 'aa19'*8
    elif attribute == 'bad_seat': state['my_index'] = True
    elif attribute == 'game_over': state['game_over'] = True
    elif attribute == 'already_won': state['won_players'].append(state['my_index'])
    elif attribute == 'response_wait': reply['action_type'] = 'wait'
    elif attribute == 'cash': hu['estimated_total_income'] = hu['known_pattern_per_payer_estimate'] = 16
    elif attribute == 'tile': reply['tile_label'] = 'Tile(wan,2)'
    elif attribute == 'payers': hu['estimated_payer_count'] = 2
    elif attribute == 'active': hu['active_opponents'] = [1, 3]
    elif attribute == 'simulation_price':
        state['win_offer'] = dict(kind='hu', payers=1, payment_per_payer=16, total_income=16)
    elif attribute == 'no_pass': body['available'] = ['hu']
    elif attribute == 'confirmed_replacement': state['rule_context']['current_draw'] = {'replacement': True}
    elif attribute == 'rob_kong': state['pending_kind'] = 'rob'
    elif attribute == 'gang_name': hu['fan_name'] += '+杠上炮'
    elif attribute == 'source_changed': state['pending_source'] = 2
    elif attribute == 'denied_confirmation': reply['analysis']['win_cash_status']['human_confirmation_required'] = False
    elif attribute == 'cooperative_exchange': body['coop_huanpai'] = True
    watcher = advice.FirstRonAdvice()
    assert watcher.review(*opening) is opening[1]
    assert watcher.review(body, reply) is reply


def test_unseen_or_unsupported_first_cannot_be_reused(pair):
    opening, (body, reply) = pair
    watcher = advice.FirstRonAdvice()
    assert watcher.review(body, reply) is reply
    watcher.review(*opening)
    assert watcher.review(body, reply) is reply
    watcher = advice.FirstRonAdvice()
    watcher.review(*opening)
    assert note(watcher.review(body, dict(reply, action_type='wait'))) is None
    assert watcher.review(body, reply) is reply


def test_second_offer_and_after_own_discard(pair):
    opening, (body, reply) = pair
    for has_intervening_request in (False, True):
        watcher = advice.FirstRonAdvice()
        watcher.review(*opening)
        assert note(watcher.review(body, reply))
        later = deepcopy(body)
        if has_intervening_request:
            watcher.review(dict(body, available=['discard']), {'action_type':'discard'})
        else:
            later['state']['remaining_tiles'] -= 1
        assert watcher.review(later, reply) is reply


def test_source_recent_kong_proof_uses_its_own_river(pair):
    _, (body, reply) = pair
    s = body['state']
    menu = set(body['available'])
    hu = reply['analysis']['hu_value']
    hand = advice._Hand(True)
    advice._update_kongs(hand, s)
    assert advice._ordinary(hand, s, hu, menu)  # seat 2 kong, seat 3 discarded
    s['opponent_melds']['3'].append(s['opponent_melds']['2'][0])
    advice._update_kongs(hand, s)
    assert not advice._ordinary(hand, s, hu, menu)
    for count in (1, 2):
        s['discards']['3'].append(s['river'][-1])
        advice._update_kongs(hand, s)
        assert advice._ordinary(hand, s, hu, menu) == (count == 2)


def test_parallel_same_offer_and_bounded_hand_memory(pair):
    opening, (body, reply) = pair
    watcher = advice.FirstRonAdvice(capacity=2)
    watcher.review(*opening)
    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(lambda _: watcher.review(body, reply), range(8)))
    assert note(replies[0]) and all(r == replies[0] for r in replies)
    for index in (1, 2):
        other = deepcopy(opening[0])
        other['room'] = f'99900{index}'
        watcher.review(other, opening[1])
    assert len(watcher._hands) == 2 and watcher.review(body, reply) is reply


def test_model_integrity_and_stock_dependency(tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        package = tmp_path/'model.json'
        package.write_bytes(advice.MODEL.read_bytes() + b' ')
        patch.setattr(advice, 'MODEL', package)
        advice._model.cache_clear()
        assert not advice.available()
    advice._model.cache_clear()
    assert advice.available()
    monkeypatch.setattr(advice.stock_evidence, 'MODEL_SHA', 'changed')
    assert not advice.available()

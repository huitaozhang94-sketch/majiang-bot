import json
from pathlib import Path
from threading import Event
from time import monotonic
from types import SimpleNamespace

from live_advice import three_draw_advice


def test_background_preview_reuses_only_the_same_board():
    release = Event()

    def compare(state, *args, **kwargs):
        assert release.wait(2)
        return {'complete':True,'board':state['board']}

    worker = three_draw_advice.BackgroundComparison(compare)
    def request(board):
        return worker({'board':board}, [1,2], 0, [1,2], monotonic()+3,
                      horizon=3,wall_range=(24,24))
    try:
        assert not request(1)['complete']
        assert not request(2)['complete']
        release.set()
        worker._job.result(timeout=2)
        assert request(1) == {'complete':True,'board':1}
        assert not request(2)['complete']
        worker._job.result(timeout=2)
        assert request(2) == {'complete':True,'board':2}
    finally:
        release.set()
        worker._executor.shutdown()


def test_three_draw_comparison_preserves_action_and_names_payment_components():
    fixture = Path(__file__).parent / 'fixtures/direct_flush_20261118.json'
    body = json.loads(fixture.read_bytes())['body']
    body.update(ruleset='sichuan', available=['discard'], big_hand={'level':1})
    body['state'].update(is_my_turn=True, game_over=False,
                         room_options={'byFengDing':5,'byZiMoJiaBei':2})
    response = dict(action_type='discard', tile_label='Tile(tong,5)', analysis={
        'decision_candidates': [
            dict(tile='Tile(tong,5)', shanten=0),
            dict(tile='Tile(tiao,2)', shanten=1),
        ],
    })
    core = SimpleNamespace(RR=SimpleNamespace(bind=lambda b:b), A=SimpleNamespace(human=lambda t:t))

    def compare(state, hand, meld_k, choices, deadline, *, horizon, wall_range):
        assert horizon == 3 and wall_range == (47,47)
        base = dict(net_value=.3, ron_win_value=.6, self_draw_win_value=.5, risk_cost=.5,
                    rival_self_draw_cost=.3, third_draw_win_value=.25)
        return dict(complete=True, room_scoring_available=True, candidates={
            choices[0]:dict(base,shanten=0), choices[1]:dict(base,net_value=.65,shanten=1),
        })

    got = three_draw_advice.review(body,response,core,compare)
    assert got['tile_label'] == response['tile_label']
    advice = got['analysis']['three_draw_comparison']
    assert advice['comparison_tile'] == 'Tile(tiao,2)' and advice['mode'] == 'advice_only'
    assert all(word in advice['display_text'] for word in ('接炮','自摸','点炮','对手先自摸'))
    assert three_draw_advice.review(body,response,core,lambda *a,**k:{'complete':False}) == response

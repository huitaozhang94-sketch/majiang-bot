import copy
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
from training.ron_table_context import describe
from live_advice.ron_table_advice import review


def replay(key):
    seed=key.split('-')[0]
    path=ROOT/'diagnostics/20261118-evening-ron-expanded/games'/f'{seed}.json'
    record=json.loads(path.read_text('utf8'))
    return next(r['observation'] for r in record['roots'] if r['root_id']==key)


def test_pass_before_own_draw_requires_strictly_higher_payout():
    report=describe(replay('901000-16'))
    assert report['order']==[3,0,1,2]
    assert not report['pre_draw_higher']
    assert report['features']['before_draw_release_cash']==0
    assert report['features']['locked_out_release_cash']>0
    assert report['features']['after_draw_release_cash']>0
    higher=describe(replay('901000-59'))
    assert higher['features']['before_draw_release_cash']>0
    assert higher['pre_draw_higher']==[24]


def test_retired_seats_reduce_payers_and_never_release():
    obs=replay('901015-42')
    data=describe(obs)
    assert data['active']==[2] and data['features']['payers']==1
    assert data['order']==[1,2]
    assert 0<data['features']['expected_wall_copies']<data['features']['wait_unseen']
    assert data['features']['before_draw_release_cash']==0
    altered=copy.deepcopy(obs)
    altered['state'].update(wall=[14]*30,hands=['private'],terminal_score=999,win_offer={'total_income':90})
    assert describe(altered)==data


def test_final_payer_displays_same_fan_draw_and_receipt_ceiling():
    import decider
    from live_advice import evening_room_scoring
    from types import SimpleNamespace
    core = SimpleNamespace(RR=evening_room_scoring.make_adapter(decider.RR), A=decider.A, label_of=decider.label_of)
    body = replay('901015-42')
    body.update(ruleset='sichuan')
    hero = body['state']['my_index']
    assert set(body['state']['won_players']) == set(range(4)) - {hero,2}
    for cash, same_fan_draw in ((2,4), (16,32), (32,32)):
        hu = dict(status='complete', win_kind='discard_win', pass_offered=True,
                  active_opponents=[2], estimated_payer_count=1, estimated_total_income=cash,
                  known_pattern_per_payer_estimate=cash, room_limit=dict(multiplier_cap=32, zimo_mode='add_fan'))
        response = dict(action_type='hu', analysis=dict(hu_value=hu))
        out = review(body, response, core)
        report = out['analysis']['ron_table_context']['last_payer']
        assert (report['same_fan_self_draw'],report['max_win_receipt'],report['max_extra_over_offer']) == (same_fan_draw,32,32-cash)
        assert '对手先胡，本局结束' in out['analysis']['explanation']
        assert out['analysis']['hu_value'] == hu and out['action_type']=='hu'
        for invalid in (dict(won_players=[0,0]),dict(room_options={}),dict(won_players=[2,3])):
            wrong = dict(body,state=dict(body['state'],**invalid))
            assert 'last_payer' not in review(wrong,response,core)['analysis']['ron_table_context']


def test_unconfirmed_room_still_reports_payers_and_keeps_current_win():
    obs=replay('901000-16')
    obs.update(ruleset='sichuan')
    obs['state']['room_options']={}
    applied={'action_type':'hu','tile_label':'Tile(wan,3)',
             'analysis':{'hu_value':{'status':'complete','win_kind':'discard_win',
                                     'active_opponents':[0,2,3]}}}
    original=copy.deepcopy(applied)
    output=review(obs,applied,None)
    assert applied==original and output['action_type']=='hu'
    assert output['analysis']['ron_table_context']['source_estimated'] is False
    assert '目前还有3家可付' in output['analysis']['explanation']
    assert '约收' not in output['analysis']['explanation']


def test_exchange_limit_replaces_unconditioned_estimate_when_passing_on_ron(monkeypatch):
    from training import ron_table_context

    def context(body):
        return dict(features={'wait_unseen': 5, 'expected_wall_copies': 3.8},
                    waits=[3, 6], suspected_flush=[], pre_draw_higher=[])

    monkeypatch.setattr(ron_table_context, 'describe', context)
    body = dict(ruleset='sichuan', available=['hu','guo'], state={'is_my_turn': False})
    decision = dict(action_type='hu', analysis=dict(
        hu_value=dict(status='complete', win_kind='discard_win', active_opponents=[1,2], estimated_total_income=4),
        exchange_wait_bounds={3: dict(unseen=4, wall_max=1)}))
    for stock in ({}, {'tiles': {3: {'wall': 3.0}, 6: {'wall': 0.8}}, 'model': 'old'}):
        decision['analysis']['wait_inventory'] = {'stock_estimate': stock}
        result = review(body, decision, None)
        report = result['analysis']['ron_table_context']
        assert report['display_expected_wall_copies'] is None
        assert report['display_wall_max'] == 2
        text = result['analysis']['explanation']
        assert '牌墙合计最多2张' in text and '3.8张' not in text
        assert result['action_type'] == 'hu' and '现在接炮' in text

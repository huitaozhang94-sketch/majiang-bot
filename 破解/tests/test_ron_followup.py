from copy import deepcopy

from live_advice.ron_followup import annotate


def fixture():
    return dict(manual_hu=True,state={'room_options':{'byBiHuAtFourCard':0}}), {
        'action_type':'hu', 'tile_label':'Tile(wan,6)', 'analysis':{
            'hu_value':dict(status='complete',win_kind='discard_win',pass_offered=True,
                            estimated_total_income=2,estimated_payer_count=1,active_opponents=[0,1],
                            room_limit=dict(multiplier_cap=32,zimo_mode='add_fan')),
            'ron_table_context':dict(wall=37,order=[0,2,1],waits=[2,5],features=dict(
                cash_now=2,payers=2,draw_cash=.856,before_draw_release_cash=0,after_draw_release_cash=.127)),
            'explanation':'按牌桌按钮操作。'}}


def test_next_rotation_is_labeled_as_gross_without_changing_hu():
    b,r=fixture()
    before=deepcopy(r)
    got=annotate(b,r)
    assert r==before and got['action_type']=='hu' and got['tile_label']==r['tile_label']
    summary=got['analysis']['ron_followup']
    assert summary['fixed_wait_next_rotation_gross']==.983
    assert '0.98' in got['analysis']['explanation'] and '只算这一轮' in got['analysis']['explanation']
    assert got['analysis']['explanation'].splitlines()[0] == '建议接胡，预计收 2 倍底分。由你确认胡／过。'
    assert annotate(b, got) is got


def test_wall_or_exchange_uncertainty_leaves_only_the_break_even_scenario():
    b,r=fixture()
    b['state']['room_options']['byBiHuAtFourCard']=1
    r['analysis']['ron_table_context']['wall']=6
    a=annotate(b,r)['analysis']['ron_followup']
    assert a['fixed_wait_next_rotation_gross'] is None and a['same_value_selfdraw_break_even']==.25
    b,r=fixture()
    r['analysis']['exchange_wait_bounds']={2:{'wall_max':0}}
    assert annotate(b,r)['analysis']['ron_followup']['fixed_wait_next_rotation_gross'] is None


def test_full_model_and_missing_scoring_are_kept():
    b,r=fixture()
    r['analysis']['ron_outcome_estimate']={'human_confirmation_required':True}
    assert annotate(b,r) is r
    b,r=fixture()
    r['analysis']['hu_value']['estimated_total_income']=None
    assert annotate(b,r) is r


def test_discard_headline_uses_verified_public_stock_and_keeps_the_action(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'srv'))
    body = dict(ruleset='sichuan', available=['discard'], state={'is_my_turn':True})
    inventory = dict(status='ready', reference='after_suggested_discard', total_unseen=3,
                     waits=[dict(tile='Tile(tong,4)',unseen=3)],
                     availability={'inventory_verified':True})
    response = dict(action_type='discard', tile_label='Tile(tiao,6)',
                    analysis=dict(shanten=0, wait_inventory=inventory, explanation='原决策说明'))
    result = annotate(body,response)
    assert result['tile_label'] == response['tile_label']
    assert result['analysis']['explanation'].splitlines() == [
        '建议打6条，听4筒。共3张公开未见。', '原决策说明']
    assert annotate(body,result) is result
    invalid = deepcopy(response)
    invalid['analysis']['wait_inventory']['total_unseen'] = 4
    assert annotate(body,invalid) is invalid
    assert annotate(dict(body,available=['hu','discard']),response) is response


def test_ready_flush_alternative_explains_the_cost_without_switching(monkeypatch):
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root/'engine'))
    monkeypatch.syspath_prepend(str(root/'srv'))
    from srv import decider as C
    monkeypatch.setitem(sys.modules,'decider',C)
    def tile(code):
        return {'suit':code//9,'rank':code%9+1}
    state = dict(my_index=3, is_my_turn=True, dingque_suit=2, remaining_tiles=43,
                 hand=list(map(tile,[2,2,9,9,9,10,12,13,14,14,15,15,16,17])),
                 river=list(map(tile,[14,13,24,15,10,16,11,0,1,12,11,26])),
                 melds=[], opponent_melds={'2':[{'type':'peng','tiles':[tile(c)]*3} for c in (19,18)]},
                 room_options=dict(byFengDing=5,byZiMoJiaBei=2,byMenQingZhongZhang=1,byKaXinWu=1))
    body = dict(ruleset='sichuan', available=['discard'], state=state)
    inventory = dict(status='ready',reference='after_suggested_discard',total_unseen=4,
                     waits=[dict(tile=f'Tile(tong,{r})',unseen=2) for r in (5,8)],
                     availability={'inventory_verified':True})
    response = dict(action_type='discard',tile_label='Tile(tong,2)',
                    analysis=dict(shanten=0,wait_inventory=inventory,
                                  danger={'Tile(tong,2)':0.0,'Tile(wan,3)':0.17}))
    result = annotate(body,response)
    info = result['analysis']['ready_flush_alternative']
    assert result['tile_label'] == 'Tile(tong,2)'
    assert info['tile'] == 'Tile(wan,3)' and info['public_draws_to_flush'] == 12
    assert '退到一向听' in result['analysis']['explanation']
    assert '0.00→0.17' in result['analysis']['explanation']
    assert 'ready_flush_alternative' not in annotate(dict(body,manual_plan={'mode':'seven_pairs'}),response)['analysis']
    assert 'ready_flush_alternative' not in annotate(dict(body,state=dict(state,remaining_tiles=4)),response)['analysis']

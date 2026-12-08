"""Describe the offered ron and future payers without changing manual decisions."""


def _last_payer(body, hu, rules):
    state = body['state']
    me, winners = state.get('my_index'), state.get('won_players')
    if (type(me) is not int or me not in range(4) or not isinstance(winners, list) or len(winners) != 2
            or any(type(seat) is not int or seat not in range(4) for seat in winners)
            or len({me, *winners}) != 3):
        return None
    other, = set(range(4)) - {me, *winners}
    cash = hu.get('estimated_total_income')
    limit = hu.get('room_limit') or {}
    if (hu.get('active_opponents') != [other] or type(hu['active_opponents'][0]) is not int
            or hu.get('pass_offered') is not True or type(hu.get('estimated_payer_count')) is not int
            or hu['estimated_payer_count'] != 1 or limit.get('zimo_mode') != 'add_fan'
            or limit.get('multiplier_cap') != 32 or type(cash) not in (int, float)
            or not 0 < cash <= 32 or hu.get('known_pattern_per_payer_estimate') != cash
            or not rules.bind(body)['state'].get(rules.KEY)):
        return None
    # A single winner can collect a hand payment only once. Kong and
    # exhaustive-draw transfers belong to separate parts of the ledger.
    return dict(opponent=other, current_estimate=cash, same_fan_self_draw=min(32, 2 * cash),
                max_win_receipt=32, max_extra_over_offer=32 - cash)


def review(body, response, C):
    s = body.get('state') or {}
    menu = set(body.get('available') or [])
    if (body.get('ruleset') != 'sichuan' or response.get('action_type') != 'hu'
            or s.get('is_my_turn') is not False or s.get('game_over')
            or not (menu & {'hu','tang'} and menu & {'guo','pass'})):
        return response
    from training.ron_table_context import describe
    analysis = response.get('analysis') or {}
    hu = analysis.get('hu_value') or {}
    if hu.get('status') != 'complete' or hu.get('win_kind') != 'discard_win':
        return response
    payers = hu.get('active_opponents')
    if not isinstance(payers,list) or not payers:
        return response
    paid = hu.get('estimated_total_income')
    now = '现在接炮由放炮者一家付'
    now += f'，按已识别牌型约收{paid:g}倍底分。' if isinstance(paid,(int,float)) else '。'
    last = _last_payer(body, hu, C.RR) if len(payers) == 1 and C is not None else None
    if last:
        extra = last['max_extra_over_offer']
        if extra:
            comparison = (f'只剩一家，同番自摸可收{last["same_fan_self_draw"]:g}倍；'
                          f'即使封顶，胡牌款比当前估值最多多{extra:g}倍底分。')
        else:
            comparison = '只剩一家，现在已按32倍封顶。改等自摸，胡牌款最多仍收32倍底分。'
        text = now + comparison + '对手先胡，本局结束。杠分和流局另结。'
    elif len(payers) == 1:
        text = now + '按当前座位记录，仅余一家可付自摸。'
    else:
        text = now + f'若随后自摸，目前还有{len(payers)}家可付；有人先胡，付款家数还会减少。'
    try:
        report=describe(body)
    except (ArithmeticError, ValueError, TypeError, KeyError, IndexError):
        report=dict(active=payers, source_estimated=False)
    else:
        chance=report['features']
        location=(analysis.get('wait_inventory') or {}).get('stock_estimate') or {}
        rows=location.get('tiles') or {}
        expected=chance['expected_wall_copies']
        bounds=analysis.get('exchange_wait_bounds') or {}
        held_outside=sum(bounds[c]['unseen']-bounds[c]['wall_max'] for c in report['waits'] if c in bounds)
        wall_max=chance['wait_unseen']-held_outside
        if held_outside:
            expected=None
            report['display_wall_max']=wall_max
        consistent=not held_outside or location.get('conditioned_on_exchange')
        if consistent and report['waits'] and all(c in rows for c in report['waits']):
            expected=sum(rows[c]['wall'] for c in report['waits'])
            report['display_stock_model']=location['model']
        report['source_estimated']=expected is not None
        report['display_expected_wall_copies']=expected
        text += f'继续原听口有{chance["wait_unseen"]}张未见'
        if held_outside:
            text += f'，按换出牌核对，牌墙合计最多{wall_max}张'
        if expected is not None:
            text += f'，留用模型估计墙内约{expected:.1f}张'
        text += '。'
        if report['suspected_flush']:
            text += ('席位'+'、'.join(str(p) for p in report['suspected_flush'])+
                     '有清一色线索，继续等有被抢先胡的风险。')
        higher=report['pre_draw_higher']
        text += ('下次摸牌前，原听口中可因加番再接的是'+
                 '、'.join(C.A.human(C.label_of(c)) for c in higher)+'。' if higher else
                 '依当前可见牌型估算，过后至下次摸牌前，原听口中没有更高番可再接。')
    if last:
        report['last_payer'] = last
    return dict(response, analysis=dict(analysis,ron_table_context=report,
                explanation=(text+'\n'+str(analysis.get('explanation') or ''))[:480]))

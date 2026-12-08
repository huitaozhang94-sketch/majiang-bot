"""Show immediate public wait information and the fixed-wait Hu comparison."""
from collections import Counter
from math import isfinite
import re


VERSION = 'ron-followup-rotation-v1'


def flush_retreat(state, action, response, legal, C):
    """Compare low-value ready with preserving all twelve main-suit tiles."""
    hand = C.hand_from_state(state)
    wall = state.get('remaining_tiles')
    if len(hand)!=14 or C.meld_k_from_state(state) or type(wall) is not int or wall<28:
        return None
    counts = Counter(code//9 for code in hand)
    suit, main_count = counts.most_common(1)[0]
    original = action['tile']
    if (main_count!=12 or len(counts)!=2 or original not in hand or original//9!=suit
            or state.get('dingque_suit') in counts):
        return None
    a = response.get('analysis') or {}
    if a.get('shanten')!=0 or a.get('risk_estimator')=='fallback':
        return None
    visible = C.visible_counts(state)
    before = hand.copy()
    before.remove(original)
    ready = C.V.summary(before,0,state,visible)
    if not ready['waits'] or max(x['fan'] for x in ready['waits'].values())>4:
        return None
    suited = [t for t in hand if t//9==suit]
    future = 0
    for draw in range(suit*9,suit*9+9):
        left = 4-visible.get(draw,0)
        if left<=0:
            continue
        after = C.V.summary(suited+[draw],0,state,visible | {draw:visible.get(draw,0)+1})
        if after['waits'] and min(x['fan'] for x in after['waits'].values())>=8:
            future += left
    if future<6:
        return None
    pressure = a.get('danger') or {}
    options = []
    for choice in legal:
        code = choice['tile']
        risk = pressure.get(C.label_of(code))
        if code//9==suit or type(risk) not in (int,float) or not 0<=risk<=.20:
            continue
        rest = hand.copy()
        rest.remove(code)
        after = C.V.summary(rest,0,state,visible)
        if after['shanten']==1 and after['ukeire']>=10:
            options.append((risk,-after['ukeire'],code,choice))
    if options:
        risk, neg_outs, _, choice = min(options,key=lambda x:x[:3])
        return choice, dict(shanten=[0,1], original_outs=ready['ukeire'], improving=-neg_outs,
                            public_draws_to_flush=future, alternative_pressure=risk)
    return None


def _ready_flush_advice(body, response, analysis):
    state = body['state']
    options = state.get('room_options') or {}
    plan = body.get('manual_plan') or {}
    if (options.get('byFengDing')!=5 or options.get('byZiMoJiaBei')!=2
            or plan.get('mode','auto')!='auto'):
        return None
    import decider as C
    from srv.advice_text import human

    state = C.RR.bind(body)['state']
    hand = C.hand_from_state(state)
    if type(state.get('dingque_suit')) is not int or state['dingque_suit'] not in range(3):
        return None
    label = response['tile_label']
    original = next((code for code in hand if C.label_of(code)==label),None)
    pressure = (analysis.get('danger') or {}).get(label)
    if original is None or type(pressure) not in (int,float) or not 0<=pressure<=1:
        return None
    legal = [{'tile':code} for code in set(hand)]
    compared = flush_retreat(state,{'tile':original},response,legal,C)
    if compared is None:
        return None
    action, values = compared
    alternative = C.label_of(action['tile'])
    text = (f"也可打{human(alternative)}追清，会退到一向听。若下摸命中{values['public_draws_to_flush']}张"
            f"公开未见改善牌之一，再打掉最后一张杂色可活听。相对点炮压力{pressure:.2f}"
            f"→{values['alternative_pressure']:.2f}。")
    return dict(values,tile=alternative,original_pressure=pressure,display_text=text,mode='advice_only')


def _discard_headline(body, response, analysis):
    from srv.advice_text import human

    state = body.get('state') or {}
    inventory = analysis.get('wait_inventory') or {}
    if (body.get('ruleset') != 'sichuan' or body.get('available') != ['discard']
            or state.get('is_my_turn') is not True or state.get('game_over')
            or analysis.get('shanten') != 0 or inventory.get('status') != 'ready'
            or inventory.get('reference') != 'after_suggested_discard'
            or (inventory.get('availability') or {}).get('inventory_verified') is not True):
        return response
    label = response.get('tile_label')
    waits = inventory.get('waits') or []
    pattern = r'Tile\((?:wan|tong|tiao),[1-9]\)'
    if (not isinstance(label,str) or not re.fullmatch(pattern,label) or not isinstance(waits,list)
            or any(not isinstance(r,dict) or not isinstance(r.get('tile'),str) or not re.fullmatch(pattern,r['tile'])
                   or type(r.get('unseen')) is not int or not 0 <= r['unseen'] <= 4 for r in waits)):
        return response
    total = sum(r['unseen'] for r in waits)
    if (not total or total != inventory.get('total_unseen')
            or len({r['tile'] for r in waits}) != len(waits)):
        return response
    names = '、'.join(human(r['tile']) for r in waits if r['unseen'])
    line = f'建议打{human(label)}，听{names}。共{total}张公开未见。'
    previous = str(analysis.get('explanation') or '')
    if previous.startswith(line):
        return response
    alternative = _ready_flush_advice(body,response,analysis)
    if alternative is not None:
        analysis = dict(analysis,ready_flush_alternative=alternative)
        line += '\n'+alternative['display_text']
    return dict(response, analysis=dict(analysis, explanation=(line+'\n'+previous).strip()))


def annotate(body, response):
    analysis = response.get('analysis') or {}
    if response.get('action_type') == 'discard':
        return _discard_headline(body, response, analysis)
    hu = analysis.get('hu_value') or {}
    context = analysis.get('ron_table_context') or {}
    features = context.get('features') or {}
    if (response.get('action_type') != 'hu' or body.get('manual_hu') is not True
            or analysis.get('ron_outcome_estimate') or (analysis.get('win_cash_advice') or {}).get('applicable')
            or hu.get('pass_offered') is not True or hu.get('win_kind') != 'discard_win'
            or hu.get('status') != 'complete'):
        return response
    limit = hu.get('room_limit') or {}
    current = hu.get('estimated_total_income')
    active = hu.get('active_opponents')
    if (limit.get('zimo_mode') != 'add_fan' or limit.get('multiplier_cap') != 32
            or type(current) not in (int,float) or not isfinite(current) or not 0 < current <= 32
            or not isinstance(active,list) or len(active) not in (1,2,3)
            or hu.get('estimated_payer_count') != 1):
        return response
    same_fan = min(32, 2 * current) * len(active)
    parts = [features.get(k) for k in ('draw_cash','before_draw_release_cash','after_draw_release_cash')]
    state = body.get('state') or {}
    options = state.get('room_options') or {}
    wall = context.get('wall')
    safe_window = (type(wall) is int and (options.get('byBiHuAtFourCard') != 1 or
                                        wall > 5 + len(active)))
    gross = None
    if (safe_window and context.get('order') and features.get('cash_now') == current
            and features.get('payers') == len(active)
            and all(type(x) in (int,float) and isfinite(x) and x >= 0 for x in parts)
            and not any(k in (analysis.get('exchange_wait_bounds') or {}) for k in context.get('waits',[]))):
        gross = sum(parts)
    headline = f'建议接胡，预计收 {current:g} 倍底分。由你确认胡／过。'
    line = headline + '\n后续收益试算（倍底分）｜'
    if gross is not None:
        line += (f'点过后保持原听口，一轮内预计胡牌收入 {gross:.2f}，比现在胡 {gross-current:+.2f}。'
                 '只算这一轮的胡牌收入，后续改听、别人先胡、点炮和流局另算。')
    else:
        line += (f'若同番自摸时仍有 {len(active)} 家付款，可收 {same_fan:g}；'
                 f'单靠这种自摸，成功率至少要 {current/same_fan:.0%}，期望胡牌收入才追平。')
    summary = dict(mode='advice_only', collect_now=current, current_payers=len(active),
                   same_value_selfdraw=same_fan, same_value_selfdraw_break_even=current/same_fan,
                   fixed_wait_next_rotation_gross=gross, human_confirmation_required=True,
                   display_text=line)
    previous = str(analysis.get('explanation') or '')
    if previous.startswith(line):
        return response
    return dict(response, analysis=dict(analysis, ron_followup=summary,
                                        explanation=(line+'\n'+previous)[:480]))

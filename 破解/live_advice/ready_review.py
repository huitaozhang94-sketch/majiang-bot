"""Compare legal ready discards when the longer-horizon model has no ranking."""

from live_advice import complete_flush_candidates as flush


def _dominates(option, baseline):
    gains = ('neutral_value', 'draw_value', 'release_value', 'draw_access', 'release_access')
    return (option['risk'] <= baseline['risk'] + 1e-9
            and all(option[k] >= baseline[k] - 1e-9 for k in gains)
            and any(option[k] > baseline[k] + 1e-9 for k in ('draw_value', 'release_value')))


def _covers(option, baseline):
    """A distribution-free comparison when some unseen tiles are in retired hands."""
    a, b = option['wait_payments'], baseline['wait_payments']
    return (option['risk'] <= baseline['risk'] and b.keys() <= a.keys()
            and all(all(x >= y for x, y in zip(a[t], b[t])) for t in b)
            and (b.keys() < a.keys() or any(a[t] != b[t] for t in b)))


def choose(body, response, C, stock, sources):
    """Only replace the incumbent for a comparable or better fixed wait and risk."""
    old = response.get('analysis') or {}
    incumbent = flush.BASE._label_code(response.get('tile_label'))
    plan = body.get('manual_plan')
    if (incumbent is None or old.get('shanten') != 0
            or body.get('available') != ['discard'] or response.get('action_type') != 'discard'
            or body.get('ruleset') != 'sichuan' or body.get('use_rl') or body.get('cooperative')
            or (plan is not None and (not isinstance(plan, dict) or plan.get('mode') != 'auto'))
            or (old.get('river_horizon') or {}).get('complete')
            or (old.get('own_turn_cash_status') or {}).get('status') == 'active'):
        return response
    state, hand = flush.BASE._state(body, C)
    if (not state or state.get('is_my_turn') is not True or state.get('game_over')
            or type(state.get('dingque_suit')) is not int or incumbent not in hand
            or not isinstance(state.get('won_players'), list)
            or any(type(s) is not int or s == state.get('my_index') for s in state['won_players'])
            or type(state.get('remaining_tiles')) is not int or state['remaining_tiles'] < 1
            or any(state.get(k) and state[k] != ['discard'] for k in ('pending_actions', 'pending', 'actions'))):
        return response
    import infer
    forced = {c for c in hand if c // 9 == state['dingque_suit']}
    legal = forced or set(hand)
    if incumbent not in legal:
        return response
    melds = len(state.get('melds') or [])
    rows = {}
    profiles = infer.infer_all(state, state['my_index'])
    if not profiles:
        return response
    limit = C.V.room_limit(state)
    cap = limit['multiplier_cap'] if limit else float('inf')
    zimo = 2 if limit and limit['zimo_mode'] == 'add_fan' else 1
    for tile in sorted(legal):
        rest = hand.copy()
        rest.remove(tile)
        if C.E.xiangting(rest, melds) != 0:
            continue
        waits = C.V.live_waits(rest, melds, state, stock)
        row = dict(neutral_value=0., wait_payments={}, waits=[C.label_of(c) for c in waits])
        if sources is not None:
            row.update(draw_value=0., release_value=0., draw_access=0., release_access=0.)
        for code, w in waits.items():
            self_value, ron_value = min(cap, zimo * w['fan']), min(cap, w['fan'])
            row['wait_payments'][C.label_of(code)] = (self_value, ron_value)
            row['neutral_value'] += w['count'] * ron_value
            if sources is None:
                continue
            if code not in sources:
                return response
            draw, release = sources[code]
            row['draw_access'] += draw
            row['release_access'] += release
            row['draw_value'] += draw * self_value
            row['release_value'] += release * ron_value
        rows[tile] = row
    if incumbent not in rows or len(rows) < 2:
        return response
    risk, _ = C.S.loss_pressure(state, state['my_index'], list(rows), profiles)
    for tile, row in rows.items():
        row['risk'] = risk[tile]
    if sources is None:
        better = [c for c in rows if _covers(rows[c], rows[incumbent])]
        chosen = max(better, key=lambda c: (len(rows[c]['waits']), rows[c]['neutral_value']), default=incumbent)
    else:
        better = [c for c in rows if _dominates(rows[c], rows[incumbent])]
        chosen = max(better, key=lambda c: (rows[c]['draw_value'], rows[c]['release_value']),
                     default=incumbent)
    review = dict(baseline=C.label_of(incumbent), selected=C.label_of(chosen),
                  changed=chosen != incumbent, candidates={C.label_of(c):v for c,v in rows.items()},
                  source_estimates=sources is not None,
                  basis=('固定听口；分别比较摸牌、他家放牌、牌型估值和即时点炮风险' if sources is not None
                         else '去向未知，逐张核对原听口、自摸与接炮基础收益及即时点炮风险'))
    if chosen == incumbent:
        return dict(response, analysis=dict(old, ready_comparison=review))
    result = C._discard_resp(chosen, hand, melds, state=state)
    analysis = result['analysis']
    for key in ('manual_plan', 'rl', 'own_turn_cash_status', 'win_cash_status', 'opponents', 'river_horizon'):
        if key in old:
            analysis[key] = old[key]
    if 'big_hand_policy' in old:
        analysis['big_hand_policy'] = dict(old['big_hand_policy'], changed=False,
                                           final_choice_source='ready_comparison')
    def describe(tile):
        waits = '、'.join(C.A.human(label) for label in rows[tile]['waits']) or '无剩余张'
        return '打%s听%s' % (C.A.human(C.label_of(tile)), waits)
    text = ('%s。另一路是%s。按牌河和副露估计，前者至少有一种来牌方式的胡牌收益更高，'
            '摸到和等到放牌的机会指标均未降低，这一打的点炮风险指标也未升高。' % (describe(chosen), describe(incumbent)))
    if sources is None:
        text = ('%s。另一路是%s。保留原有活口及各张的牌型收益，同时增加可胡牌种或提高牌型收益，'
                '即时点炮风险指标未升高。各张在墙的数量未知。' % (describe(chosen), describe(incumbent)))
    result['reason'] = analysis['note'] = text
    analysis['ready_comparison'] = review
    analysis['wait_inventory'] = C.WI.describe(body, result)
    analysis['chance_analysis'] = C.CH.describe_chances(body, result)
    analysis['explanation'] = (text + '\n' + C.A.describe(body, result))[:480]
    return result

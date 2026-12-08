"""Apply a bounded public-board comparison to the final automatic discard."""

from math import isfinite
from time import monotonic

from live_advice import complete_flush_candidates as flush


def _annotate(response, review):
    return dict(response, analysis=dict(response.get('analysis') or {}, river_horizon=review))


def review_discard(body, response, C, compare):
    state = body.get('state') or {}
    plan = body.get('manual_plan')
    settings = flush._settings(body.get('big_hand'))
    old = response.get('analysis') or {}
    if (body.get('ruleset') != 'sichuan' or response.get('action_type') != 'discard'
            or body.get('available') != ['discard'] or state.get('is_my_turn') is not True
            or state.get('game_over') or body.get('use_rl') or body.get('cooperative')
            or (plan is not None and (not isinstance(plan, dict) or plan.get('mode') != 'auto'))
            or not settings or not settings['level']
            or any(state.get(k) and state[k] != ['discard'] for k in ('pending_actions','pending','actions'))):
        return response
    bound_body = C.RR.bind(body)
    state, hand = flush.BASE._state(bound_body, C)
    if (state is None or type(state.get('dingque_suit')) is not int
            or state.get('my_index') in (state.get('won_players') or [])
            or any(c // 9 == state['dingque_suit'] for c in hand)):
        return response
    baseline = flush.BASE._label_code(response.get('tile_label'))
    if baseline not in hand:
        return response
    meld_k = len(state.get('melds') or [])
    candidates = {}
    for code in sorted(set(hand)):
        rest = list(hand)
        rest.remove(code)
        candidates[code] = C.E.xiangting(rest, meld_k)
    if candidates[baseline] not in (0, 1):
        return response
    choices = [c for c, shanten in candidates.items() if 0 <= shanten <= candidates[baseline]]
    if len(choices) < 2:
        return response
    try:
        metrics = compare(state, hand, meld_k, choices, monotonic() + .45)
    except (ValueError, KeyError, TypeError, ArithmeticError):
        metrics = dict(complete=False, reason='incomplete_public_state')
    rows = metrics.get('candidates') or {}
    if not metrics.get('complete') or set(rows) != set(choices) or any(
            not isinstance(row, dict) or any(type(row.get(k)) not in (int, float) or not isfinite(row[k])
                                           for k in ('net_value','win_value','risk_cost'))
            for row in rows.values()):
        return _annotate(response, dict(complete=False, reason=metrics.get('reason') or 'incomplete_pool',
                                        changed=False))

    verified_rules = C.RR.clear_multiplier(state) is not None
    old_pressure = {}
    if not verified_rules:
        import infer
        profiles = infer.infer_all(state, state['my_index'])
        old_pressure, _ = C.S.loss_pressure(state, state['my_index'], choices, profiles)
    allowed = [baseline]
    for code in choices:
        if code == baseline:
            continue
        base_scenarios = rows[baseline].get('scenario_net') or {}
        scenarios = rows[code].get('scenario_net') or {}
        if set(base_scenarios) != {'neutral','retention','higher_loss'} or set(scenarios) != set(base_scenarios):
            continue
        if any(not isfinite(scenarios[s]) or not isfinite(base_scenarios[s])
               or scenarios[s] <= base_scenarios[s] + 1e-9 for s in base_scenarios):
            continue
        # Where settlement options are unknown, do not silently price extra
        # risk with an assumed room cap. Compare reward and loss separately.
        if verified_rules or (rows[code]['win_value'] >= rows[baseline]['win_value']
                              and rows[code]['risk_cost'] <= rows[baseline]['risk_cost']
                              and old_pressure[code] <= old_pressure[baseline]):
            allowed.append(code)
    chosen = max(allowed, key=lambda c: rows[c]['net_value'])
    protected = (old.get('own_turn_cash_status') or {}).get('status') == 'active'
    if protected or rows[chosen]['net_value'] <= rows[baseline]['net_value'] + 1e-9:
        chosen = baseline
    changed = chosen != baseline
    review = dict(metrics, candidates={C.label_of(c):rows[c] for c in choices},
                  baseline=C.label_of(baseline), selected=C.label_of(chosen), changed=changed,
                  public_loss_pressure={C.label_of(c):v for c,v in old_pressure.items()},
                  room_scoring_verified=verified_rules, existing_settlement_model_active=protected)
    if changed:
        result = C._discard_resp(chosen, hand, meld_k, state=state)
        analysis = result['analysis']
        for key in ('manual_plan','rl','own_turn_cash_status','win_cash_status','opponents'):
            if key in old:
                analysis[key] = old[key]
        if 'big_hand_policy' in old:
            analysis['big_hand_policy'] = dict(old['big_hand_policy'], changed=False,
                                               final_choice_source='river_horizon')
        analysis['wait_inventory'] = C.WI.describe(bound_body, result)
        analysis['chance_analysis'] = C.CH.describe_chances(bound_body, result)
    else:
        result = dict(response)
        analysis = dict(old)
        result['analysis'] = analysis
    competitor = max((c for c in choices if c != chosen), key=lambda c:rows[c]['net_value'])
    def option(c):
        row = rows[c]
        patterns = row.get('patterns_by_gross_value') or {}
        route = '，主要靠' + max(patterns, key=patterns.get) if patterns else ''
        if 'ron_win_value' in row and 'self_draw_win_value' in row:
            income = '接炮收入 %.2f、自摸收入 %.2f' % (row['ron_win_value'], row['self_draw_win_value'])
        else:
            income = '胡牌收入 %.2f' % row['win_value']
        return '打%s%s，%s、点炮成本 %.2f' % (C.A.human(C.label_of(c)), route, income, row['risk_cost'])
    units = '估算基础倍数' if verified_rules else '相对估值'
    text = '两摸前瞻（%s）：%s；%s。' % (units, option(chosen), option(competitor))
    if metrics.get('rival_self_draw_modeled') is False:
        text += '这项比较未计付他家自摸。'
    if protected:
        text += '最终采用当前房规的终局收益模型。'
    elif (not verified_rules and rows[competitor]['net_value'] > rows[chosen]['net_value']
          and old_pressure[competitor] > old_pressure[chosen]):
        text += '房规未核实，且%s的即时点炮风险指标较高（%.2f 对 %.2f）。' % (
            C.A.human(C.label_of(competitor)), old_pressure[competitor], old_pressure[chosen])
    elif not verified_rules:
        text += '房规未核实，额外的点炮风险仅供比较。'
    direct = next((r for r in (old.get('big_hand_policy') or {}).get('candidates', [])
                   if r.get('clearance') == 'already_cleared'), None)
    if direct and direct.get('continuations'):
        label = direct['tile']
        branch = direct['continuations'][0]
        example = '摸%s再打%s' % (C.A.human(C.label_of(branch['draw'])),
                                C.A.human(C.label_of(branch['next_discard'])))
        text += '\n打%s可清杂色，%d种进张能转清一色听牌（公开未见%d张，如%s）。' % (
            C.A.human(label), direct['path_count'], direct['first_draw_copies'], example)
    if changed:
        result['reason'] = text
        analysis['note'] = text
    analysis['river_horizon'] = review
    tail = C.A.describe(bound_body, result) if changed else old.get('explanation', '')
    analysis['explanation'] = (text + '\n' + tail)[:480]
    return result

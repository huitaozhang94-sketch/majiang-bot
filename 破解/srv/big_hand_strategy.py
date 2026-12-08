"""Bounded, explicit use of the native big-hand controls in automatic mode.

Only real one-shanten flush/seven-pair continuations are compared. Scores use
the same public unseen pool and 3/4-own-draw windows as strategy_value; they are
neither calibrated win probabilities nor monetary/settlement expected returns.
"""
from collections import Counter
from copy import deepcopy
import math
import re
from time import monotonic

from tile_state import tile_code, visible_counts


BUDGET_SECONDS = .60
MAX_ROUTES = 12
WINDOWS = (3, 4)
SCOPE = 'one_shanten_public_first_draw'
BASIS = ('公开未见牌含对手暗手，不等于牌墙；按均匀未见库存、一摸转活听后固定听口比较3/4摸。'
         '省略未改善分支；扣相对损失压力与退向听罚分，模型分数不是实战收益或胜率。')


def _settings(raw):
    if not isinstance(raw, dict) or not all(k in raw for k in ('level', 'step_penalty', 'min_draws')):
        return None
    level, penalty, draws = raw['level'], raw['step_penalty'], raw['min_draws']
    if type(level) is not int or level not in (0, 1, 2):
        return None
    if (type(penalty) not in (int, float) or not 0 <= penalty <= 100
            or not math.isfinite(penalty)):
        return None
    if type(draws) is not int or not 0 <= draws <= 108:
        return None
    return {'level': level, 'step_penalty': float(penalty), 'min_draws': draws}


def _result(response, policy, code, reason, *, complete=False, changed=False, **details):
    result = deepcopy(response)
    if not isinstance(result.get('analysis'), dict):
        result['analysis'] = {}
    result['analysis']['big_hand_policy'] = dict(
        policy, reason_code=code, reason=reason, complete=complete, changed=changed, **details)
    return result


def _label_code(label):
    match = re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)', str(label))
    return tile_code({'suit': match[1], 'rank': int(match[2])}) if match else None


def _state(body, C):
    raw = body.get('state')
    if not isinstance(raw, dict):
        return None, None
    state = dict(raw)
    lack = state.get('dingque_suit')
    if type(lack) is not int or lack not in (0, 1, 2):
        seat = state.get('my_index')
        ds = state.get('dingque_suits') or {}
        lack = ds.get(str(seat), ds.get(seat))
        state['dingque_suit'] = lack if type(lack) is int and lack in (0, 1, 2) else None
    hand = C.hand_from_state(state)
    if not isinstance(state.get('hand'), list) or len(hand) != len(state['hand']):
        return None, None
    groups = state.get('melds') or []
    if not isinstance(groups, list) or len(groups) > 4 or len(hand) + 3 * len(groups) != 14:
        return None, None
    physical = Counter(hand)
    for group in groups:
        if not isinstance(group, dict):
            return None, None
        tiles = [tile_code(t) for t in group.get('tiles') or []]
        if len(tiles) not in (3, 4) or None in tiles or len(set(tiles)) != 1:
            return None, None
        physical.update(tiles)
    if any(n > 4 for n in physical.values()):
        return None, None
    return state, hand


def _seven_pairs_values(hand, meld_k, state, visible, pool, deadline, C):
    """Complete first-draw group, retaining only certified live seven-pair waits."""
    import seven_pairs as Q
    import strategy_value as S
    values = {h: 0.0 for h in WINDOWS}
    paths = 0
    copies_used = 0
    lack = state.get('dingque_suit')
    for draw in range(27):
        if monotonic() >= deadline:
            return None
        copies = max(0, 4-visible.get(draw, 0))
        if not copies or draw // 9 == lack:
            continue
        drawn = hand + [draw]
        if Q.profile(drawn, meld_k, state)['pairs'] != 6:
            continue
        next_visible = dict(visible)
        next_visible[draw] = next_visible.get(draw, 0) + 1
        best = {h: 0.0 for h in WINDOWS}
        for discard in sorted(set(drawn)):
            if monotonic() >= deadline:
                return None
            rest = list(drawn); rest.remove(discard)
            profile = Q.profile(rest, meld_k, state)
            if not profile['eligible'] or profile['pairs'] != 6 or not profile['legal_suits']:
                continue
            waits = C.V.live_waits(rest, meld_k, state, next_visible)
            waits = {c: info for c, info in waits.items()
                     if Q.profile(rest+[c], meld_k, state)['complete']}
            value = C.V.wait_summary(waits, state)
            for h in WINDOWS:
                best[h] = max(best[h], S.ready_value(value, pool-1, h-1))
        if any(best.values()):
            paths += 1
            copies_used += copies
        for h in WINDOWS:
            values[h] += copies / pool * best[h]
    if monotonic() >= deadline:
        return None
    return {'windows': values, 'path_count': paths, 'first_draw_copies': copies_used}


def _routes(hand, meld_k, state, visible, pool, baseline, deadline, C):
    import strategy_value as S
    import seven_pairs as Q
    routes = []
    for discard in sorted(set(hand) - {baseline}):
        if monotonic() >= deadline:
            return None
        rest = list(hand); rest.remove(discard)
        # Full 13-equivalent hand, including melds and seven-pair shape. Never
        # use the shanten of a hand with its unwanted tiles simply removed.
        if C.E.xiangting(rest, meld_k) != 1 or not C.V.legal_suits(rest, state):
            continue
        for suit in range(3):
            if suit == state.get('dingque_suit') or sum(c // 9 != suit for c in rest) != 1:
                continue
            paths = S.flush_continuations(rest, meld_k, state, visible, suit, deadline)
            if paths is None:
                return None
            if paths:
                routes.append({'code': discard, 'tile': C.label_of(discard), 'route': 'FLUSH',
                               'suit': suit, 'shanten': 1, 'path_count': len(paths),
                               'first_draw_copies': sum(p['copies'] for p in paths),
                               'windows': {h: S.flush_value(paths, pool, h) for h in WINDOWS}})
        pair_profile = Q.profile(rest, meld_k, state)
        if pair_profile['eligible'] and pair_profile['near'] and pair_profile['shanten'] == 1:
            value = _seven_pairs_values(rest, meld_k, state, visible, pool, deadline, C)
            if value is None:
                return None
            if value['path_count']:
                routes.append({'code': discard, 'tile': C.label_of(discard), 'route': 'QIDUI',
                               'suit': None, 'shanten': 1, **value})
        if len(routes) > MAX_ROUTES:
            return None
    return None if monotonic() >= deadline else routes


def _compare(body, response, state, hand, settings, policy, C):
    import strategy_value as S
    import infer as I

    deadline = monotonic() + BUDGET_SECONDS
    if monotonic() >= deadline:
        return _result(response, policy, 'budget_exhausted', '计算超时，整组结果作废，保持原建议')
    meld_k = len(state.get('melds') or [])
    code = _label_code(response.get('tile_label'))
    if code is None or code not in hand:
        return _result(response, policy, 'invalid_baseline', '原弃牌无法与手牌对应，保持原建议')
    rest = list(hand); rest.remove(code)
    shanten = C.E.xiangting(rest, meld_k)
    if shanten not in (0, 1) or not C.V.legal_suits(rest, state):
        return _result(response, policy, 'outside_scope', '仅比较完整手牌的听牌或一向听基线，保持原建议')
    visible = visible_counts(state)
    pool = sum(max(0, 4-visible.get(c, 0)) for c in range(27))
    if pool < max(WINDOWS):
        return _result(response, policy, 'insufficient_inventory', '公开未见库存不足比较窗口，保持原建议')
    routes = _routes(hand, meld_k, state, visible, pool, code, deadline, C)
    if routes is None:
        return _result(response, policy, 'budget_exhausted', '计算未能完成整组候选，保持原建议')
    if not routes:
        return _result(response, policy, 'no_supported_route', '没有可证实活听后续的一向听清色或七对候选',
                       complete=True, candidates=[])
    if shanten == 0:
        value = C.V.summary(rest, meld_k, state, visible)
        windows = {h: S.ready_value(value, pool, h) for h in WINDOWS}
    else:
        windows = S.one_shanten_values(rest, meld_k, state, visible, pool, deadline)
        if windows is None:
            return _result(response, policy, 'budget_exhausted', '基线窗口未完整算完，保持原建议')
    seat = state.get('my_index', 0)
    profiles = I.infer_all(state, seat)
    codes = sorted({code} | {r['code'] for r in routes})
    pressure, _ = S.loss_pressure(state, seat, codes, profiles)
    baseline = {'tile': C.label_of(code), 'shanten': shanten, 'windows': windows,
                'loss_pressure': pressure[code],
                'scores': {h: windows[h]-pressure[code] for h in WINDOWS}}
    required = WINDOWS if settings['level'] == 1 else (4,)
    candidates = []
    for route in routes:
        cost = settings['step_penalty'] * max(0, route['shanten']-shanten)
        candidate = dict(route, step_cost=cost, loss_pressure=pressure[route['code']],
                         scores={h: route['windows'][h]-pressure[route['code']]-cost for h in WINDOWS})
        candidate['admitted'] = all(candidate['scores'][h] > baseline['scores'][h] + 1e-9 for h in required)
        candidates.append(candidate)
    if monotonic() >= deadline:
        return _result(response, policy, 'budget_exhausted', '最后计算超过时限，整组结果作废，保持原建议')
    all_scores = [v for item in [baseline]+candidates for part in ('windows', 'scores') for v in item[part].values()]
    if not all(math.isfinite(v) for v in all_scores):
        return _result(response, policy, 'model_unavailable', '窗口分数无效，保持原建议')
    detail = {'baseline': baseline, 'candidates': [{k: v for k, v in x.items() if k != 'code'} for x in candidates],
              'unseen_pool': pool, 'required_windows': list(required)}
    admitted = [x for x in candidates if x['admitted']]
    if not admitted:
        return _result(response, policy, 'baseline_preferred', '追大候选未通过同窗口风险及罚分比较，保持原建议',
                       complete=True, **detail)
    chosen = max(admitted, key=lambda x: (x['scores'][4], -x['loss_pressure'], -x['code']))
    action = C._discard_resp(chosen['code'], hand, meld_k, state=state)
    route_cn = '清一色' if chosen['route'] == 'FLUSH' else '七对'
    reason = '搏大牌%d档：比较公开库存%s摸窗口、相对风险和退向听罚分，选择%s一向听路线' % (
        settings['level'], '/'.join(map(str, required)), route_cn)
    action['reason'] = reason
    action['analysis'].update(route=chosen['route'], route_cn=route_cn, note=reason,
                              value_chase=chosen['shanten'] > shanten)
    if monotonic() >= deadline:
        return _result(response, policy, 'budget_exhausted', '弃牌分析组装超过时限，整组结果作废，保持原建议')
    return _result(action, policy, 'selected_route', reason, complete=True, changed=True,
                   selected_route=chosen['route'], selected_suit=chosen['suit'], **detail)


def _early_flush(body,response,state,hand,settings,policy,C):
    """Keep a strong early suit without worsening full-hand shanten or risk.

    This is a structural preference, not the one-draw value model or net EV.
    It covers earlier hands that the certified one-shanten search excludes.
    """
    import route as R
    import strategy_value as S
    import infer as I
    import defense as D
    code=_label_code(response.get('tile_label'));mk=len(state.get('melds') or [])
    if code not in hand:return None
    rest=list(hand);rest.remove(code);baseline_xt=C.E.xiangting(rest,mk)
    if baseline_xt not in (2,3):return None
    if C.Q.profile(hand,mk,state).get('pairs',0)>=5:return None
    material=R.flush_material(hand,state)
    if material is None:return None
    seat=state.get('my_index',0);profiles=I.infer_all(state,seat)
    threat=max(D.threat_level(state,seat),min(1.,1.15*max([p.get('tenpai_prob',0) for p in profiles.values()] or [0.])))
    if threat>=.6:return None
    vis=visible_counts(state)
    for suit in range(3):
        if suit==state.get('dingque_suit') or code//9!=suit:continue
        if material['meld_suits'] and material['meld_suits']!={suit}:continue
        target_count=sum(c//9==suit for c in hand)+3*mk
        if target_count<9 or sum(c//9!=suit for c in rest)<2:continue
        # Exact public supply cannot support even the target concealed length.
        available=sum(hand.count(c)+max(0,4-vis.get(c,0)) for c in range(suit*9,suit*9+9))
        if available<14-3*mk:continue
        options=[]
        for discard in sorted(set(hand)):
            if discard//9==suit:continue
            after=list(hand);after.remove(discard)
            xt=C.E.xiangting(after,mk)
            if xt<=baseline_xt and C.V.legal_suits(after,state):options.append((xt,discard))
        if not options:continue
        codes=[code]+[c for _,c in options]
        pressure,_=S.loss_pressure(state,seat,codes,profiles)
        accepted=[(xt,pressure[c],c) for xt,c in options if pressure[c]<=pressure[code]+1e-9]
        if not accepted:
            return _result(response,dict(policy,scope='early_flush_structure_public_risk'),
                'early_flush_risk_rejected','已有清一色雏形，但清杂色会增加相对损失压力，本次暂不追清',
                complete=True,changed=False,selected_suit=suit,baseline_pressure=pressure[code],
                early_candidates=[{'tile':C.label_of(c),'shanten':xt,'loss_pressure':pressure[c]} for xt,c in options])
        xt,_,chosen=min(accepted)
        result=C._discard_resp(chosen,hand,mk,state=state)
        reason='早期追清：已有%d张同门面子当量，同等或更低实际向听且相对损失压力不增加，先清杂色' % target_count
        result['reason']=reason
        result['analysis'].update(route='FLUSH',route_cn='清一色',note=reason)
        return _result(result,dict(policy,scope='early_flush_structure_public_risk'),
            'early_flush_structure',reason,complete=True,changed=True,selected_route='FLUSH',selected_suit=suit,
            baseline_shanten=baseline_xt,selected_shanten=xt,
            baseline_pressure=pressure[code],selected_pressure=pressure[chosen],
            comparison_basis='同门保留、完整手牌向听与相对损失压力约束；非成牌概率、模拟收益或净收益保证')
    return None


def apply_big_hand(body: dict, response: dict) -> dict:
    """Apply explicit native controls before manual_strategy, preserving inputs."""
    if 'big_hand' not in body:
        return response
    settings = _settings(body.get('big_hand'))
    policy = {'settings': settings, 'scope': SCOPE, 'basis': BASIS}
    if settings is None:
        return _result(response, policy, 'invalid_settings', '搏大牌设置无效，保持原建议；档位0至2、罚分0至100、摸牌门槛0至108')
    manual = body.get('manual_plan')
    if manual is not None and not (isinstance(manual, dict) and manual.get('mode') == 'auto'):
        return _result(response, policy, 'manual_plan_priority', '人工指定路线优先，搏大牌档位暂不接管')
    if settings['level'] == 0:
        return _result(response, policy, 'level_zero', '搏大牌0档，不新增追大退听，沿用原建议')
    if response.get('action_type') != 'discard':
        return _result(response, policy, 'not_discard', '当前动作不属于弃牌比较；胡牌保留人工确认建议')
    import decider as C
    state, hand = _state(body, C)
    if state is None:
        return _result(response, policy, 'incomplete_state', '手牌或副露快照不完整，保持原建议')
    pending = state.get('pending_actions') or state.get('pending') or state.get('actions') or []
    menu = {str(a).lower() for a in list(body.get('available') or []) + list(pending)}
    if 'discard' not in menu or state.get('is_my_turn') is False:
        return _result(response, policy, 'not_discard_menu', '当前没有明确可出牌菜单，保持原建议')
    if state.get('game_over') or state.get('my_index') in (state.get('won_players') or []):
        return _result(response, policy, 'finished_hand', '本家已胡或本局结束，保持原建议')
    if any(c // 9 == state.get('dingque_suit') for c in hand):
        return _result(response, policy, 'forced_lack', '定缺强制清门优先，不以搏大牌改弃牌')
    remaining = state.get('remaining_tiles')
    if type(remaining) is not int:
        return _result(response, policy, 'unknown_draw_horizon', '剩余牌墙未知，不能证明本家还能摸够门槛，保持原建议',
                       own_draws_available=None)
    import strategy_value as S
    own_draws = S.own_draw_horizon(state, cap=108)
    policy['own_draws_available'] = own_draws
    if own_draws < max(settings['min_draws'], max(WINDOWS)):
        return _result(response, policy, 'insufficient_draws', '按当前活跃人数轮转，本家未来摸牌不足门槛或完整窗口，保持原建议')
    try:
        early=_early_flush(body,response,state,hand,settings,policy,C)
        if early is not None:return early
        return _compare(body, response, state, hand, settings, policy, C)
    except (ValueError, TypeError, KeyError, OverflowError):
        return _result(response, policy, 'model_unavailable', '公开信息模型未能完成合法比较，保持原建议')

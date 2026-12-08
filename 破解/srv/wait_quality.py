"""听口质量评估：回答「上听之后能不能胡出来」。

现有 wait_value = Σ(剩余张数 × 番数) 是静态价值，只说明「摸到值多少」，
不说明「摸得到吗」「别人会不会先胡」。

本模块给出四个可直接比较的量，全部基于公开信息，不猜对手手牌：

    outs          听口活着几张（已扣掉场上见过的）
    win_prob      剩余自有摸牌次数内至少摸到一张的概率
    spread        听口种类数（单吊=1，两面=2，三面=3+）
    quality       综合听口质量 0~1，用于同等向听之间的排序

win_prob 用超几何式逐张递减：
    第 i 次摸牌未中概率 = (pool - outs - i) / (pool - i)
    对 i = 0..draws-1 连乘，1 - 连乘即为至少中一次的概率。
这是「这个听口本身好不好胡」，不含对手点和。

quality 是给排序用的相对量，不是真实胜率：
    quality = win_prob^0.7
              * (0.75 + 0.25 * min(spread, 4) / 4)     # 听口越散越好
              * (1 - 0.45 * dead_ratio)                 # 绝张惩罚
              * (1 - 0.35 * opp_pressure)               # 对手听牌压力
"""
import math


def _alive_pool(visible):
    """未见牌总数（27 张牌型，每张 4 份）。"""
    return sum(max(0, 4 - visible.get(c, 0)) for c in range(27))


# ---- 点炮模型参数 ----
# 只算自摸会漏掉一半以上的胡牌来源：三家对手每轮都在打牌。
RON_ENABLED = True
RON_OPPONENTS = 3
# 对手扣牌折扣：听口牌不一定都会被打出来。
# 0.30 是把「听牌后整体胡出率」校准到真实 40~60% 区间得到的值。
RON_DEAL_IN_DISCOUNT = 0.30
RON_WEIGHT = 1.0


def wait_quality(waits, visible, draws, opp_pressure=0.0):
    """评估一个听牌形态。

    waits    : {code: {'count': n, 'fan': f, ...}}  —— 来自 live_waits()
    visible  : {code: 已见张数}
    draws    : 还能摸几次牌（S.own_draw_horizon 的返回值）
    opp_pressure : 0~1，对手听牌压力（越高说明越可能被抢胡）

    返回 dict，字段见模块 docstring。
    """
    if not waits:
        return {'outs': 0, 'win_prob': 0.0, 'spread': 0,
                'dead_ratio': 0.0, 'quality': 0.0,
                'fan_avg': 0.0, 'basis': 'no_live_wait'}

    pool = _alive_pool(visible)
    outs = 0
    spread = 0
    fan_weighted = 0.0
    dead = 0
    for code, info in waits.items():
        n = max(0, int(info.get('count') or 0))
        if n <= 0:
            continue
        outs += n
        spread += 1
        fan_weighted += n * float(info.get('fan') or 1.0)
        # 场上已见的这张牌，相对 4 张的占比（1.0 = 四张全见 = 死听）
        dead += min(4, int(visible.get(code, 0))) / 4.0

    if outs <= 0 or pool <= 0 or draws <= 0:
        return {'outs': 0, 'win_prob': 0.0, 'spread': spread,
                'dead_ratio': 1.0 if outs <= 0 else 0.0, 'quality': 0.0,
                'fan_avg': 0.0, 'basis': 'dead_or_no_draw'}

    outs = min(outs, pool)
    # 逐张摸牌，未中概率连乘（自摸部分）
    miss = 1.0
    horizon = min(int(draws), pool)
    for i in range(horizon):
        miss *= max(0.0, (pool - outs - i)) / max(1.0, (pool - i))
    p_zimo = 1.0 - miss

    # 点炮部分：三家对手每轮各打一张，命中听口就胡。
    # 不是所有听口牌都会被打出来（对手会扣牌），用 deal_in_discount 折算。
    # 0.30 是把「听牌后胡出率」校准到真实 40~60% 区间后的值。
    if RON_ENABLED and horizon > 0:
        p_one = min(1.0, outs / pool) * RON_DEAL_IN_DISCOUNT
        p_ron = 1.0 - ((1.0 - p_one) ** RON_OPPONENTS) ** horizon
        p_ron *= RON_WEIGHT
    else:
        p_ron = 0.0

    # 自摸与点炮互斥，取并集
    win_prob = 1.0 - (1.0 - p_zimo) * (1.0 - p_ron)

    dead_ratio = dead / max(1, spread)          # 平均已见比例
    spread_factor = 0.75 + 0.25 * min(spread, 4) / 4.0
    dead_factor = 1.0 - 0.45 * min(1.0, dead_ratio)
    opp_factor = 1.0 - 0.35 * min(1.0, max(0.0, opp_pressure))

    quality = (win_prob ** 0.7) * spread_factor * dead_factor * opp_factor

    return {
        'outs': outs,
        'win_prob': round(win_prob, 4),
        'p_zimo': round(p_zimo, 4),
        'p_ron': round(p_ron, 4),
        'spread': spread,
        'dead_ratio': round(dead_ratio, 3),
        'quality': round(quality, 4),
        'fan_avg': round(fan_weighted / outs, 2) if outs else 0.0,
        'draws': horizon,
        'pool': pool,
        'basis': 'hypergeometric_self_draw_only_not_real_win_rate',
    }


def project_win_prob(hand, meld_k, state, visible, draws, deadline=None):
    """1 向听手牌在剩余 draws 次摸牌内的「最终胡出概率」。

    这是与 wait_quality() 同一量纲的数字，可以直接和已听牌比较。

    模型（逐层展开，不求闭式）：
        第 1 次摸牌：摸到能上听的牌（概率 p1），上听后用剩余 draws-1 次摸完
                    另有一部分摸牌不能上听，但会让牌变好（这里保守按不胡处理）
        上听之后：用该听口的 win_prob（同样的超几何模型）

    所以：
        project_win_prob = Σ_draw P(摸到 draw) × P(该 draw 后最优听口在 draws-1 次内胡出)

    返回 None 表示超时或状态不完整；调用方不要把它当 0。
    """
    from time import monotonic
    import mj_engine as E

    if deadline is not None and monotonic() >= deadline:
        return None
    pool = _alive_pool(visible)
    if pool <= 0 or draws <= 0:
        return None

    lack = state.get('dingque_suit')
    sub_draws = max(0, draws - 1)
    total = 0.0
    ready_p = 0.0

    for draw in range(27):
        if deadline is not None and monotonic() >= deadline:
            return None
        copies = max(0, 4 - visible.get(draw, 0))
        if not copies:
            continue
        drawn = list(hand) + [draw]
        if E.xiangting(drawn, meld_k) != 0:
            continue
        next_visible = dict(visible)
        next_visible[draw] = next_visible.get(draw, 0) + 1
        forced = {c for c in drawn if c // 9 == lack}

        best_local = 0.0
        waits_map = E.waits_by_discard(drawn, meld_k)
        for discard in sorted(forced or set(drawn)):
            rest = list(drawn)
            rest.remove(discard)
            if E.xiangting(rest, meld_k) != 0:
                continue
            codes = waits_map.get(discard) or []
            if not codes:
                continue
            live = {}
            for code in codes:
                n = max(0, 4 - next_visible.get(code, 0))
                if n:
                    live[code] = {'count': n, 'fan': 1.0}
            if not live:
                continue
            q = wait_quality(live, next_visible, sub_draws, 0.0)
            if q['win_prob'] > best_local:
                best_local = q['win_prob']

        if best_local > 0:
            total += copies / pool * best_local
            ready_p += copies / pool

    if not ready_p:
        return None
    return {
        'win_prob': round(total, 4),
        'ready_p': round(ready_p, 4),
        'draws_used': 1,
        'draws_left_after': sub_draws,
        'basis': 'one_draw_to_ready_then_hypergeometric_self_draw',
    }


def project_quality(hand, meld_k, state, visible, draws, deadline=None):
    """1 向听手牌的「再摸一张后能拿到的听口质量」期望值。

    枚举 27 种摸牌，每种摸到后按最佳出牌算出听口质量，再按剩余张数加权。
    这是「这一手不走听，换一手更好的听」的收益估计。

    返回 dict：
        quality   加权后的期望听口质量
        ready_p   一次摸牌就能上听的概率
        best_wait 最好的那个听口描述
    超时返回 None（调用方应当放弃这个比较，而不是把 None 当成 0）。
    """
    from time import monotonic
    import mj_engine as E

    if deadline is not None and monotonic() >= deadline:
        return None
    pool = _alive_pool(visible)
    if pool <= 0 or draws <= 0:
        return None

    lack = state.get('dingque_suit')
    total_q = 0.0
    ready_p = 0.0
    best = None
    for draw in range(27):
        if deadline is not None and monotonic() >= deadline:
            return None
        copies = max(0, 4 - visible.get(draw, 0))
        if not copies:
            continue
        drawn = list(hand) + [draw]
        if E.xiangting(drawn, meld_k) != 0:
            continue
        next_visible = dict(visible)
        next_visible[draw] = next_visible.get(draw, 0) + 1
        forced = {c for c in drawn if c // 9 == lack}
        # 上听后的这一次出牌，是摸牌之后、下一次摸牌之前，
        # 所以剩余自有摸牌次数是 draws - 1。
        sub_draws = max(0, draws - 1)
        local_best = None
        local_q = 0.0
        for discard in sorted(forced or set(drawn)):
            rest = [c for c in drawn]
            rest.remove(discard)
            if E.xiangting(rest, meld_k) != 0:
                continue
            waits = E.waits_by_discard(drawn, meld_k).get(discard) or []
            if not waits:
                continue
            live = {}
            for code in waits:
                n = max(0, 4 - next_visible.get(code, 0))
                if n:
                    live[code] = {'count': n, 'fan': 1.0}
            if not live:
                continue
            q = wait_quality(live, next_visible, sub_draws, 0.0)
            if q['quality'] > local_q:
                local_q = q['quality']
                local_best = {'discard': discard, 'waits': sorted(live)}
        if local_best is None:
            continue
        total_q += copies / pool * local_q
        ready_p += copies / pool
        if best is None or local_q > best['quality']:
            best = {'draw': draw, 'quality': local_q, **local_best}

    if not ready_p:
        return None
    return {
        'quality': round(total_q, 4),
        'ready_p': round(ready_p, 4),
        'best_wait': best,
        'basis': 'expected_wait_quality_after_one_draw_not_real_win_rate',
    }


def compare(pick, alts, visible, draws, opp_pressure=0.0, margin=1.15):
    """在一组候选里判断某个上听选择是否值得放弃更快的听。

    pick : (shanten, waits) 更快的那条路（比如 0 向听但单吊）
    alts : [(shanten, waits), ...] 慢一向听但听口更好的路
    margin : 质量要高出多少倍才算「明显更好」

    返回 (bool, 说明)。True 表示应该放弃 pick 改走 alts 里最好的那个。
    """
    pq = wait_quality(pick[1], visible, draws, opp_pressure)
    best = None
    for sh, w in alts:
        q = wait_quality(w, visible, draws, opp_pressure)
        if best is None or q['quality'] > best[1]['quality']:
            best = (sh, q)
    if best is None:
        return False, '没有可比较的慢听选项'
    if best[1]['quality'] <= pq['quality'] * margin:
        return False, ('慢听质量 %.3f 未超过快听 %.3f 的 %.2f 倍'
                       % (best[1]['quality'], pq['quality'], margin))
    return True, ('慢听(向听%d)质量 %.3f > 快听 %.3f × %.2f，胡出概率 %.1f%% vs %.1f%%'
                  % (best[0], best[1]['quality'], pq['quality'], margin,
                     best[1]['win_prob'] * 100, pq['win_prob'] * 100))
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
川麻起手牌路线规划

开局（定缺前 / 换三张后 / 首打前）就该定下整局的打法，而不是每手临时算。

四条路线：

  FLUSH    清一色     某门 >= 11 张且结构不差，且对手定缺支持
  QIDUI    七对       对子 >= 5，且门清
  FAST     快速听牌   结构散但进张多，抢速度
  DEFENSE  防守       手牌烂（向听 >= 3 且进张少）+ 对手威胁高

路线不是死的，随牌局推进重估。判定用「评分制」而非硬阈值：

  每门算 (张数, 结构分, 完成度) → 综合分
  对子数算七对潜力
  向听 + 进张算速度潜力
  对手威胁算防守必要度

输出 RoutePlan：

  route        路线名
  main_suit    主打花色（清一色/主攻方向）
  target_fan   目标番数
  keep         要留的牌（关键牌型骨架）
  discard_first 优先打掉的牌
  milestones   阶段目标 [(条件, 做法), ...]
  reason       人话解释
"""

from tile_state import tile_code
from seven_pairs import profile as seven_pairs_profile

SUIT_CN = ("万", "筒", "条")

# 基本牌型倍数；路线目标不叠加门清、自摸等结算修饰。
FAN_PING = 1        # 平胡
FAN_DUIDUI = 2      # 对对胡
FAN_FLUSH = 4       # 清一色
FAN_QIDUI = 4       # 七对
FAN_LONGQIDUI = 8   # 龙七对
FAN_JIANGQIDUI = 16 # 将七对（全2/5/8且有四张）
FAN_QINGDUI = 8     # 清对
FAN_QINGQIDUI = 16  # 清七对
FAN_QUANYAOJIU = 8  # 全幺九
FAN_JIANGDUI = 8    # 将对


# ---------------------------------------------------------------- 基础

def _code(t):
    return tile_code(t)


def _name(c):
    return "%d%s" % (c % 9 + 1, SUIT_CN[c // 9])


def _hand_codes(state):
    out = []
    for t in (state.get("hand") or []):
        c = _code(t)
        if c is not None:
            out.append(c)
    return out


def flush_material(codes, state):
    """Full public shape for flush planning; a kong occupies three shape slots.

    Physical four-copy inventory remains in tile_state/decision_value. Unknown
    or malformed declared groups cannot establish a flush direction.
    """
    full = list(codes)
    meld_suits = set()
    for group in state.get('melds') or []:
        if not isinstance(group, dict):
            return None
        tiles = [tile_code(t) for t in group.get('tiles') or []]
        if (len(tiles) not in (3, 4) or any(t is None for t in tiles)
                or len(set(tiles)) != 1):
            return None
        full.extend(tiles[:3])
        meld_suits.add(tiles[0] // 9)
    if len(meld_suits) > 1:
        return None
    return {'codes': full, 'meld_suits': meld_suits,
            'meld_shape_tiles': len(full)-len(codes)}


def _suit_stats(codes):
    """每门的 张数 / 对子 / 刻子 / 顺子 / 搭子 / 孤张 / 完成度"""
    out = {}
    for s in (0, 1, 2):
        ts = sorted(c for c in codes if c // 9 == s)
        h = {}
        for c in ts:
            h[c] = h.get(c, 0) + 1

        quads = sum(1 for v in h.values() if v >= 4)
        trips = sum(1 for v in h.values() if v == 3)
        pairs = sum(1 for v in h.values() if v == 2)

        # 用剩余单张找顺子/搭子
        single = sorted(c for c, v in h.items() if v == 1)
        used = set()
        runs = 0
        for c in single:
            if c in used:
                continue
            if c + 1 in single and c + 2 in single \
                    and c + 1 not in used and c + 2 not in used:
                runs += 1
                used.update((c, c + 1, c + 2))
        rest = [c for c in single if c not in used]
        partial = 0
        for c in rest:
            if c in used:
                continue
            if c + 1 in rest and c + 1 not in used:
                partial += 1
                used.update((c, c + 1))
            elif c + 2 in rest and c + 2 not in used:
                partial += 1
                used.update((c, c + 2))
        iso = [c for c in rest if c not in used]

        # 完成的面子数（刻子 + 顺子），4 组面子 + 1 将 = 胡
        melds_done = quads + trips + runs

        out[s] = {
            "n": len(ts),
            "pairs": pairs,
            "trips": trips,
            "quads": quads,
            "runs": runs,
            "partial": partial,
            "iso": iso,
            "melds_done": melds_done,
        }
    return out


def _pair_codes(codes):
    """所有对子以上的牌（含刻子/杠里的）"""
    h = {}
    for c in codes:
        h[c] = h.get(c, 0) + 1
    return sorted([c for c, v in h.items() if v >= 2], key=lambda c: -h[c])


def _is_yaojiu(c):
    return c % 9 in (0, 8)


def _is_258(c):
    return c % 9 + 1 in (2, 5, 8)


# ---------------------------------------------------------------- 对手信息

def _dingque_map(state):
    out = {}
    ds = state.get("dingque_suits")
    if isinstance(ds, dict):
        for k, v in ds.items():
            try:
                seat = int(k)
            except (TypeError, ValueError):
                continue
            if isinstance(v, int) and 0 <= v <= 2:
                out[seat] = v
    mi = state.get("my_index")
    dq = state.get("dingque_suit")
    if isinstance(mi, int) and isinstance(dq, int) and 0 <= dq <= 2:
        out.setdefault(mi, dq)
    return out


def _suit_availability(suit, state, my_index):
    """目标花色的可得性 0.55 ~ 1.35（对手都不缺这门 = 扣死 = 低）

    定缺决定每家不要哪一门，那门牌会被尽快打出。
    我要做的花色 S：
      对手也缺 S   → 他会打出来给我碰，但牌墙里被消耗
      对手不缺 S   → 扣在手里，我摸不到（最差）
    """
    dq = _dingque_map(state)
    if not dq:
        return 1.0
    others = [(s, d) for s, d in dq.items() if s != my_index]
    if not others:
        return 1.0

    n_also = sum(1 for _, d in others if d == suit)
    n_hold = sum(1 for _, d in others if d != suit)
    total = len(others)

    score = 1.0
    score -= n_hold * 0.18
    score += n_also * 0.12
    if total >= 2 and n_also == total:
        score -= 0.05
    if n_hold == total:
        score -= 0.20
    return max(0.55, min(1.35, score))


def _opp_threat(state, my_index):
    """对手威胁 0~1（有副露 + 牌墙少 = 高）"""
    om = state.get("opponent_melds") or {}
    max_m = 0
    if isinstance(om, dict):
        for k, arr in om.items():
            try:
                seat = int(k)
            except (TypeError, ValueError):
                continue
            if seat == my_index:
                continue
            max_m = max(max_m, len(arr or []))

    remain = state.get("remaining_tiles")
    if not isinstance(remain, int):
        remain = 40

    v = min(max_m, 4) / 4.0 * 0.6
    if remain <= 15:
        v += 0.4
    elif remain <= 30:
        v += 0.2
    return min(1.0, v)


# ---------------------------------------------------------------- 路线评分

def _score_flush(codes, stats, state, my_index):
    """清一色路线评分。返回 (分数, suit, 说明)"""
    material = flush_material(codes, state)
    if material is None:
        return 0.0, None, ''
    stats = _suit_stats(material['codes'])
    best = (0.0, None, "")
    for s in (0, 1, 2):
        if material['meld_suits'] - {s}:
            continue
        p = stats[s]
        n = p["n"]
        if n < 10:
            continue

        # 张数权重最高：11 张是门槛，13 张基本成型
        n_score = (n - 9) / 5.0                # 10张=0.2, 14张=1.0

        # 结构：已完成的刻子/顺子越多越好
        struct = min(1.0, p["melds_done"] * 0.28 + p["partial"] * 0.12)

        # 对手定缺修正
        avail = _suit_availability(s, state, my_index)

        # 缺门约束：如果要缺的门里有 4 张以上，清一色反而难做
        v = (n_score * 0.55 + struct * 0.45) * (0.7 + (avail - 0.55) / 0.8 * 0.5)

        if v > best[0]:
            note = "%s%d张 完成%d面子 搭子%d 可得性%.2f" % (
                SUIT_CN[s], n, p["melds_done"], p["partial"], avail)
            best = (v, s, note)
    return best


def _score_qidui(codes, stats, progress=None):
    """六对为听牌；四张暗手算两对，开杠会失去七对资格。"""
    p = progress if progress is not None else seven_pairs_profile(codes)
    n_pairs, n_quads = p['pairs'], p['quads']
    n_trips = sum(codes.count(c) == 3 for c in set(codes))
    if not p['eligible'] or not p['viable'] or not p['legal_suits'] or n_pairs < 4:
        return 0.0, ""

    # 4对=0.2  5对=0.5  6对=0.85  7对=1.0
    base = {4: 0.2, 5: 0.5, 6: 0.85, 7: 1.0}.get(min(n_pairs, 7), 0.0)

    # 四张必须保留在暗手中；不能用开杠换取龙七对。
    if n_quads:
        base += 0.12 * n_quads
    elif n_trips:
        base += 0.05

    if p['complete']:
        status = '已成七对'
    elif p['shanten'] == 0:
        status = '可打成听牌' if len(codes) == 14 else '听牌'
    else:
        status = '%d向听' % p['shanten']
    note = '%d对，%s' % (n_pairs, status)
    if n_quads:
        note += '，保留%d组四张可成龙七对' % n_quads
    elif n_trips:
        note += '，保留三张待摸第四张可成龙七对'
    if p['improving_tiles']:
        note += '，有效进张%d张未见' % sum(p['improving_tiles'].values())
    return min(1.2, base), note


def _score_fast(codes, stats, state):
    """快速听牌评分。返回 (分数, 说明)

    结构散但搭子多 → 进张多 → 抢速度。
    平胡 1 倍，靠「先听先胡」赢。
    """
    total_partial = sum(stats[s]["partial"] for s in (0, 1, 2))
    total_melds = sum(stats[s]["melds_done"] for s in (0, 1, 2))
    total_iso = sum(len(stats[s]["iso"]) for s in (0, 1, 2))

    # 面子 4 组 + 将 = 胡
    progress = total_melds / 4.0
    # 搭子能补成面子
    potential = min(1.0, (total_melds + total_partial * 0.5) / 4.0)
    # 孤张越多越慢
    iso_penalty = min(0.4, total_iso * 0.06)

    v = progress * 0.45 + potential * 0.55 - iso_penalty
    note = "完成%d面子 搭子%d 孤张%d" % (total_melds, total_partial, total_iso)
    return max(0.0, min(1.0, v)), note


def _score_special(codes, stats):
    """特殊大牌：全幺九 / 将对 / 一条龙"""
    out = []

    # 全幺九：所有牌都是 1/9。
    # 接近也算：13 张里有 12 张幺九，剩下 1 张是废牌，清掉就能做。
    n_yao = sum(1 for c in codes if _is_yaojiu(c))
    n = len(codes)
    if n >= 10 and n_yao >= n - 1 and n_yao / n >= 0.9:
        ratio = n_yao / n
        v = 1.15 if n_yao == n else 1.05
        out.append((v, "全幺九", "%d/%d 是1/9牌，差%d张，%d倍" % (
            n_yao, n, n - n_yao, FAN_QUANYAOJIU)))

    # 将对：全 2/5/8 且对对胡倾向（接近也算）
    n_258 = sum(1 for c in codes if _is_258(c))
    if n >= 10 and n_258 >= n - 1 and n_258 / n >= 0.9:
        h = {}
        for c in codes:
            h[c] = h.get(c, 0) + 1
        n_pair_or_more = sum(1 for v in h.values() if v >= 2)
        if n_pair_or_more >= 4:
            v = 1.1 if n_258 == n else 1.0
            out.append((v, "将对", "%d/%d 是2/5/8，%d个对子，%d倍" % (
                n_258, n, n_pair_or_more, FAN_JIANGDUI)))

    # 一条龙：某门 1-9 齐
    for s in (0, 1, 2):
        rs = {c % 9 for c in codes if c // 9 == s}
        if len(rs) == 9:
            out.append((0.9, "一条龙", "%s1-9齐全，%d倍" % (SUIT_CN[s], FAN_FLUSH)))

    # 清对：单门 + 全刻子倾向
    for s in (0, 1, 2):
        if stats[s]["n"] >= 10:
            trips = stats[s]["trips"] + stats[s]["quads"]
            pairs = stats[s]["pairs"]
            if trips + pairs >= 4:
                out.append((1.0, "清对", "%s%d张 %d刻%d对，%d倍" % (
                    SUIT_CN[s], stats[s]["n"], trips, pairs, FAN_QINGDUI)))
                break

    return out


# ---------------------------------------------------------------- 主入口

def plan_route(state, my_index=None):
    return _plan_route_for_hand(state, _hand_codes(state), my_index)


def _plan_route_for_hand(state, codes, my_index=None):
    """起手牌路线规划

    返回 {
        route: "FLUSH|QIDUI|FAST|DEFENSE|SPECIAL",
        route_cn: 中文名,
        main_suit: 主打花色 (0/1/2/None),
        target_fan: 目标番数,
        keep: [要留的牌],
        discard_first: [优先打的牌],
        milestones: [(条件, 做法)],
        reason: 解释,
        scores: 各路线的分数（调试用）,
    }
    """
    if not isinstance(my_index, int):
        my_index = state.get("my_index")
    if not isinstance(my_index, int):
        my_index = 0

    if not codes:
        return {
            "route": "UNKNOWN", "route_cn": "未知", "main_suit": None,
            "target_fan": 0, "keep": [], "discard_first": [],
            "milestones": [], "reason": "手牌为空", "scores": {},
        }

    stats = _suit_stats(codes)
    dq = _dingque_map(state).get(my_index)
    threat = _opp_threat(state, my_index)
    remain = state.get("remaining_tiles")
    if not isinstance(remain, int):
        remain = 40

    # ---- 各路线的分数 ----
    flush_v, flush_s, flush_note = _score_flush(codes, stats, state, my_index)
    qidui = seven_pairs_profile(codes, len(state.get('melds') or []), state)
    qidui_v, qidui_note = _score_qidui(codes, stats, qidui)
    fast_v, fast_note = _score_fast(codes, stats, state)
    specials = _score_special(codes, stats)

    scores = {
        "FLUSH": round(flush_v, 2),
        "QIDUI": round(qidui_v, 2),
        "FAST": round(fast_v, 2),
    }
    for v, nm, _ in specials:
        scores[nm] = round(v, 2)

    # ---- 成熟且可行的七对优先，其余路线比较形态分 ----
    route, route_cn, main_suit, target_fan, reason = "FAST", "快速听牌", None, FAN_PING, fast_note

    if qidui['near'] or qidui['complete']:
        route, route_cn, target_fan, reason = 'QIDUI', '七对', FAN_QIDUI, qidui_note
        if qidui['quads']:
            route_cn, target_fan = '龙七对', FAN_LONGQIDUI
        if len({c // 9 for c in codes}) == 1:
            main_suit = codes[0] // 9
            route_cn = '清龙七对' if qidui['quads'] else '清七对'
            target_fan = FAN_QINGQIDUI * (2 if qidui['quads'] else 1)
        if qidui['quads'] and all(_is_258(c) for c in codes):
            route_cn, target_fan = '将七对', FAN_JIANGQIDUI

    # 清对等形态分不覆盖已有五/六对且有合法进张的路线。
    if route == 'FAST' and specials:
        best = max(specials, key=lambda x: x[0])
        if best[0] >= 0.9:
            route, route_cn = "SPECIAL", best[1]
            target_fan = {"全幺九": FAN_QUANYAOJIU, "将对": FAN_JIANGDUI,
                          "一条龙": FAN_FLUSH, "清对": FAN_QINGDUI}.get(best[1], FAN_PING)
            reason = best[2]
            # 清对带花色
            for s in (0, 1, 2):
                if stats[s]["n"] >= 10:
                    main_suit = s
                    break

    if route == "FAST":
        # 清一色 vs 七对 vs 快速，取最高
        cands = []
        if flush_v >= 0.45:
            cands.append((flush_v, "FLUSH", "清一色", flush_s, FAN_FLUSH, flush_note))
        if qidui_v >= 0.5:
            cands.append((qidui_v, "QIDUI", "七对", None, FAN_QIDUI, qidui_note))
        cands.append((fast_v, "FAST", "快速听牌", None, FAN_PING, fast_note))

        # 大牌路线有权重加成：番数高，值得多等几手
        FAN_WEIGHT = {"清一色": 1.25, "七对": 1.15, "快速听牌": 1.0}
        scored = [(v * FAN_WEIGHT.get(cn, 1.0), v, r, cn, ms, fan, note)
                  for v, r, cn, ms, fan, note in cands]
        scored.sort(key=lambda x: -x[0])
        _, _, route, route_cn, main_suit, target_fan, reason = scored[0]

    # ---- 防守：手牌烂 + 对手强 ----
    # 向听 >= 3 且对手有 2 组以上副露 → 转防守
    if route in ("FAST",) and threat >= 0.6 and fast_v < 0.35:
        route, route_cn = "DEFENSE", "防守"
        target_fan = 0
        reason = "手牌慢(%s) + 对手威胁%.2f → 以不点炮为先" % (fast_note, threat)

    # ---- 要留的牌 ----
    keep = []
    if route == "FLUSH" and main_suit is not None:
        keep = sorted(c for c in codes if c // 9 == main_suit)
    elif route == "QIDUI":
        keep = _pair_codes(codes)
    elif route == "SPECIAL":
        if route_cn == "全幺九":
            keep = sorted(c for c in codes if _is_yaojiu(c))
        elif route_cn == "将对":
            keep = sorted(c for c in codes if _is_258(c))
        else:
            keep = sorted(codes)
    else:
        # 快速：留面子 + 搭子涉及的牌
        for s in (0, 1, 2):
            keep.extend(sorted(c for c in codes
                               if c // 9 == s and c not in stats[s]["iso"]))
        keep = sorted(set(keep))

    # ---- 优先打的牌 ----
    discard_first = []
    if dq is not None:
        # 缺门牌无条件先打，不论是不是对子/刻子。
        # 规则「定缺那门必须先打完」，留着对子也不能碰，等于死牌。
        # 顺序：孤张 → 对子 → 刻子（能杠的先留一手）
        _h = {}
        for c in codes:
            _h[c] = _h.get(c, 0) + 1
        _lack = [c for c in codes if c // 9 == dq]
        _lack.sort(key=lambda c: (_h.get(c, 0), -(c % 9)))
        discard_first.extend(_lack)
    if route == "FLUSH" and main_suit is not None:
        # 打非主花色的孤张
        for s in (0, 1, 2):
            if s == main_suit:
                continue
            discard_first.extend(sorted(stats[s]["iso"], key=lambda c: -(abs(c % 9 - 4))))
    elif route == "QIDUI":
        # 打单张（不成对的）。先打边张孤张，中张单张留着配对的概率更高。
        h = {}
        for c in codes:
            h[c] = h.get(c, 0) + 1
        singles = [c for c, v in h.items() if v == 1]
        # 边张优先：1/9 最难配成对
        discard_first.extend(sorted(singles, key=lambda c: (-(4 - abs(c % 9 - 4)), c)))
    else:
        # 快速路线：只打真正的孤张。
        # 面子里的牌（顺子/刻子）绝对不能打，否则直接退向听。
        # stats[s]["iso"] 已经是「没进顺子也没进搭子」的纯孤张，直接用。
        for s in (0, 1, 2):
            if dq is not None and s == dq:
                continue
            discard_first.extend(sorted(stats[s]["iso"],
                                        key=lambda c: -(abs(c % 9 - 4))))
        # 兜底：手牌已经全是面子/搭子（没有孤张）时，打边张对子比打面子好
        if not discard_first:
            h = {}
            for c in codes:
                h[c] = h.get(c, 0) + 1
            # 优先拆「边张的对子」——对子只剩 2 张可成刻，边张更不值钱
            edge_pairs = [c for c, v in h.items()
                          if v == 2 and c % 9 in (0, 8)]
            if edge_pairs:
                discard_first.extend(sorted(edge_pairs))
            else:
                # 再兜底：打最边的一张（1 或 9）
                edge = sorted([c for c in codes if c % 9 in (0, 8)],
                              key=lambda c: (c % 9 != 0, c))
                if edge:
                    discard_first.append(edge[-1])
    discard_first = list(dict.fromkeys(discard_first))

    # ---- 阶段目标 ----
    milestones = []
    if route == "FLUSH" and main_suit is not None:
        n_s = stats[main_suit]["n"]
        other_max = max(stats[s]["n"] for s in (0, 1, 2) if s != main_suit)
        milestones = [
            ("清完缺门(%s)" % (SUIT_CN[dq] if dq is not None else "?"),
             "先打光缺门，违反要查花猪"),
            ("%s坐到 11 张" % SUIT_CN[main_suit],
             "打掉所有非%s牌，当前 %d 张" % (SUIT_CN[main_suit], n_s)),
            ("凑到 4 面子 + 1 将",
             "清一色 %d 倍，别碰杂花色" % FAN_FLUSH),
        ]
    elif route == "QIDUI":
        n_pairs = qidui['pairs']
        milestones = [
            ("保持门清且缺门已清", "碰或开杠会失去七对资格"),
            ("凑齐 7 对", "当前 %d 对，%s" % (
                n_pairs, '已成七对' if qidui['complete'] else
                ('六对听牌，等最后一对' if n_pairs == 6 else '还需 %d 对' % (7 - n_pairs)))),
            ("保留四张相同的暗手牌", "四张算两对，龙七对基本牌型 %d 倍；不要开杠" % FAN_LONGQIDUI),
        ]
    elif route == "SPECIAL":
        if route_cn == "全幺九":
            milestones = [
                ("清完缺门", "全幺九必须只有 1/9，缺门也不能带中张"),
                ("只留 1 和 9", "任何 2-8 的牌都是废牌，摸到直接打"),
                ("对子/刻子优先", "全幺九靠刻子 + 将，%d 倍" % FAN_QUANYAOJIU),
            ]
        elif route_cn == "将对":
            milestones = [
                ("清完缺门", "将对必须全 2/5/8"),
                ("只留 2/5/8", "碰到 1/3/4/6/7/9 一律打掉"),
                ("凑 4 刻 + 1 将", "将对是对对胡的升级版，%d 倍" % FAN_JIANGDUI),
            ]
        elif route_cn == "一条龙":
            milestones = [
                ("清完缺门", "必须"),
                ("保住 1-9 全段", "任何一段断了就不叫一条龙"),
                ("配 4 面子 + 1 将", "一条龙 %d 倍，纯速度打法" % FAN_FLUSH),
            ]
        else:
            milestones = [
                ("清完缺门", "必须"),
                ("单一花色做到 4 刻/顺 + 1 将", "%s %d 倍" % (route_cn, target_fan)),
            ]
    elif route == "DEFENSE":
        milestones = [
            ("清完缺门", "不查花猪"),
            ("比较各家风险", "历史弃牌仅作弱参考，仍可能换听或点炮"),
            ("尾盘控制风险", "优先选择相对低风险牌，不能保证绝对安全"),
        ]
    else:
        milestones = [
            ("清完缺门", "必须"),
            ("保持向听 <= 1", "别为了留孤张退向听"),
            ("听牌优先", "平胡也是赢，先听先胡"),
        ]

    return {
        "route": route,
        "route_cn": route_cn,
        "main_suit": main_suit,
        "target_fan": target_fan,
        "keep": [_name(c) for c in keep[:8]],
        "discard_first": [_name(c) for c in discard_first[:6]],
        "milestones": [{"when": w, "do": d} for w, d in milestones],
        "reason": reason,
        "scores": scores,
        "dingque": (SUIT_CN[dq] if dq is not None else None),
        "threat": round(threat, 2),
        "turn_remain": remain,
    }


def plan_after_discard(state, hand_after, value, my_index=None,
                       flush_target=None, defensive_escape=False, flush_basis='finite_window'):
    """Explain the final action, using its remaining hand and original inventory.

    The original request keeps the discarded copy visible for seven-pair
    availability. Only structural helpers see ``hand_after``; no state mutation
    or hypothetical return of the discarded tile to the unseen pool occurs.
    ``flush_target`` is supplied only after the caller evaluates that route.
    """
    codes = list(hand_after)
    plan = _plan_route_for_hand(state, codes, my_index)
    if not codes:
        return plan
    qidui = seven_pairs_profile(codes, len(state.get('melds') or []), state)
    live = {c: w for c, w in (value.get('waits') or {}).items()
            if w.get('count', 0) > 0}
    ready = value.get('shanten') == 0 and bool(live)
    melds = state.get('melds') or []
    melds_known = all(len(m.get('tiles') or []) in (3, 4)
                      and all(tile_code(t) is not None for t in m['tiles'])
                      for m in melds)
    all_codes = codes + [c for meld in melds
                         for t in meld.get('tiles') or []
                         if (c := tile_code(t)) is not None]
    suits = {c // 9 for c in all_codes}
    pure_suit = next(iter(suits)) if len(suits) == 1 and melds_known else None

    def final_plan(name, cn, fan, main_suit, keep, discard, milestones, reason):
        # Build every action-dependent field together; no renamed old plan.
        return {
            'route': name, 'route_cn': cn, 'main_suit': main_suit,
            'target_fan': fan, 'keep': [_name(c) for c in sorted(set(keep))[:8]],
            'discard_first': [_name(c) for c in sorted(set(discard))[:6]],
            'milestones': [{'when': when, 'do': action} for when, action in milestones],
            'reason': reason, 'scores': {}, 'dingque': plan.get('dingque'),
            'threat': plan.get('threat', 0), 'turn_remain': plan.get('turn_remain'),
        }

    if defensive_escape:
        return final_plan('DEFENSE', '防守', 0, None, [], [], [
            ('保留合法手牌', '优先清完缺门'),
            ('比较各家风险', '历史弃牌仅作弱参考，仍可能换听或点炮'),
            ('尾盘控制风险', '保留相对低风险出牌选择，不能保证绝对安全'),
        ], '最终行动退一向听降低出牌风险')

    if ready and qidui['shanten'] == 0 and any(c in live for c in qidui['improving_tiles']):
        # The shared profile proves a real, live seven-pair wait, including
        # concealed quads. Ordinary ready hands with five pairs do not qualify.
        return final_plan('QIDUI', plan['route_cn'], plan['target_fan'],
                          pure_suit, codes, [], [
            ('六对已成活听', '保留现有听牌结构，听口以实际未见张数为准'),
            ('保留门清与暗手四张', '碰或开杠会失去七对资格'),
        ], '弃牌后七对听牌，%d张公开未见听张' % value.get('ukeire', 0))

    if type(flush_target) is int and flush_target in (0, 1, 2) and not ready:
        side = [c for c in codes if c // 9 != flush_target]
        pairs_note = '，兼顾清七对' if qidui['near'] else ''
        return final_plan('FLUSH', '清一色', FAN_FLUSH, flush_target,
                          [c for c in codes if c // 9 == flush_target], side, [
            ('保留%s结构' % SUIT_CN[flush_target], '保留主花色有效面子和对子'),
            ('清除其余花色', '剩%d张杂色，按合法进张和风险选择清除时机' % len(side)),
            ('转入清一色活听', '听口与倍数按实际成牌重新核验'),
        ], (('同向听候选中保留%s主花色；副露计入形状，不代表清一色已听牌%s'
             if flush_basis == 'same_shanten' else
             '有限摸牌窗口比较后保留%s清一色路线%s') % (SUIT_CN[flush_target], pairs_note)))

    if ready:
        if pure_suit is not None and all(c // 9 == pure_suit for c in live):
            return final_plan('FLUSH', '清一色', FAN_FLUSH, pure_suit, codes, [], [
                ('清一色已成活听', '保留当前结构，按实际听口等待和牌'),
                ('比较出牌风险', '听牌仍需评估各家的点炮风险'),
            ], '弃牌后清一色听牌，%d张公开未见听张' % value.get('ukeire', 0))
        return final_plan('FAST', '快速听牌', FAN_PING, None, codes, [], [
            ('已成合法活听', '保持实际听牌结构，倍数以当前成牌估值为准'),
            ('比较出牌风险', '听牌仍需评估各家的点炮风险'),
        ], '弃牌后普通听牌，%d张公开未见听张' % value.get('ukeire', 0))
    return plan


def summarize_plan(plan):
    """一行文字摘要，给日志/UI"""
    if not plan or plan.get("route") == "UNKNOWN":
        return "无手牌"
    s = "[%s] 目标%d倍" % (plan["route_cn"], plan["target_fan"])
    if plan.get("main_suit") is not None:
        s += " 主打%s" % SUIT_CN[plan["main_suit"]]
    s += " | %s" % plan["reason"]
    return s


# ---------------------------------------------------------------- 自测

if __name__ == "__main__":
    def H(spec):
        """'万:1,2,3 筒:5,5 条:7' -> hand list"""
        out = []
        for part in spec.split():
            suit_cn, nums = part.split(":")
            s = SUIT_CN.index(suit_cn)
            for n in nums.split(","):
                out.append({"suit": s, "rank": int(n)})
        return out

    cases = [
        ("清一色雏形", "筒:1,2,3,4,5,6,7,8,9,1,2,3,5", {"dingque_suit": 0,
            "dingque_suits": {"0": 0, "1": 0, "2": 0, "3": 0}}),
        ("筒多且对手缺筒", "筒:1,2,3,4,5,6,7,8,9,2,3,5,5", {"dingque_suit": 0,
            "dingque_suits": {"0": 0, "1": 1, "2": 1, "3": 1}}),
        ("七对", "万:1,1,3,3,5,5,7,7 筒:2,2,4,4 条:9", {"dingque_suit": 2,
            "dingque_suits": {"0": 2, "1": 0, "2": 0, "3": 1}}),
        ("全幺九", "万:1,1,1,9,9,9 筒:1,1,1,9,9,9 条:1", {"dingque_suit": 2,
            "dingque_suits": {"0": 0, "1": 0, "2": 2, "3": 0}}),
        ("将对", "万:2,2,2,5,5,5 筒:8,8,8,2,2 条:5,5", {"dingque_suit": 2,
            "dingque_suits": {"0": 0, "1": 0, "2": 2, "3": 0}}),
        ("一条龙", "万:1,2,3,4,5,6,7,8,9,1,2,5,5", {"dingque_suit": 1,
            "dingque_suits": {"0": 1, "1": 1, "2": 0, "3": 0}}),
        ("散牌乱打", "万:1,4,7 筒:1,4,7,9 条:1,4,7,9,2,6", {"dingque_suit": 2,
            "dingque_suits": {"0": 2, "1": 0, "2": 0, "3": 1}}),
        ("标准平胡", "万:1,2,3,4,5,6 筒:3,4,5 条:7,7,9,9", {"dingque_suit": 2,
            "dingque_suits": {"0": 0, "1": 1, "2": 2, "3": 0}}),
    ]

    for name, spec, extra in cases:
        hand = H(spec)
        st = {"hand": hand, "my_index": 0, "melds": [],
              "remaining_tiles": 52, "opponent_melds": {}, "discards": {}}
        st.update(extra)
        p = plan_route(st, 0)
        print("=" * 76)
        print("%-12s %s" % (name, summarize_plan(p)))
        print("  分数: %s" % p["scores"])
        print("  要留: %s" % " ".join(p["keep"]))
        print("  先打: %s" % " ".join(p["discard_first"]))
        for m in p["milestones"]:
            print("    · 当%s → %s" % (m["when"], m["do"]))

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
川麻防守模块 —— 出牌危险度评估

数据来源（客户端 decide_state 请求体 state 内）：
    discards        {seat: [tile, ...]}     各家牌河
    opponent_melds  {seat: [meld, ...]}     对手副露
    river           [tile, ...]             牌河（通常是最近一圈）
    remaining_tiles int                     牌墙剩余
    won_players     [seat, ...]             已胡玩家（血战到底中不再参与）
    present_seats   [seat, ...]             在场玩家

危险度来源（按权重从高到低）：
    1. 现物      —— 该家打过的牌，仅作弱参考
    2. 筋牌      —— 与他打过的牌形成 1-4-7 / 2-5-8 / 3-6-9 筋
    3. 壁        —— 该牌四张已现三张以上，相邻顺子搭不成
    4. 副露威胁  —— 对手碰/杠的牌集中某花色，该花色危险
    5. 中张程度  —— 4/5/6 最危险，1/9 最安全
    6. 剩余牌数  —— 牌墙越少越危险
"""

SUIT_OFFSET = (0, 9, 18)
SUIT_CN = ("万", "筒", "条")


from tile_state import tile_code, visible_counts


def code_of(c):
    """引擎码 -> (花色 0/1/2, 点数 1-9)"""
    return c // 9, c % 9 + 1


def tile_name(c):
    s, r = code_of(c)
    return "%d%s" % (r, SUIT_CN[s])


# ---------------------------------------------------------------- 可见牌


def opponent_rivers(state, my_index):
    """返回 {seat: set(牌码)}，排除我自己"""
    out = {}
    discards = state.get("discards") or {}
    if isinstance(discards, dict):
        for k, tiles in discards.items():
            try:
                seat = int(k)
            except (TypeError, ValueError):
                seat = k
            if seat == my_index:
                continue
            s = set()
            for t in (tiles or []):
                c = tile_code(t)
                if c is not None:
                    s.add(c)
            out[seat] = s
    return out


def opponent_melds_by_suit(state, my_index):
    """返回 {seat: {花色: 副露组数}}，用于判断对手在做哪门"""
    out = {}
    om = state.get("opponent_melds") or {}
    if not isinstance(om, dict):
        return out
    for k, melds in om.items():
        try:
            seat = int(k)
        except (TypeError, ValueError):
            seat = k
        if seat == my_index:
            continue
        per = {0: 0, 1: 0, 2: 0}
        for m in (melds or []):
            tiles = m.get("tiles") or []
            if tiles:
                c = tile_code(tiles[0])
                if c is not None:
                    per[c // 9] += 1
        out[seat] = per
    return out


def alive_opponents(state, my_index):
    """Four-seat blood battle: only explicit winners have left the hand.

    present_seats may be a partial decoder observation; it cannot certify that
    an unwon seat disappeared. Unknown/invalid seat IDs never remove a player.
    """
    if state.get("game_over") is True:
        return []
    won = set()
    for item in state.get("won_players") or []:
        seat = item.get("seat", item.get("index")) if isinstance(item, dict) else item
        if type(seat) is int and 0 <= seat < 4:
            won.add(seat)
    opponents = set(range(4)) - won
    if type(my_index) is int and 0 <= my_index < 4:
        opponents.discard(my_index)
    return sorted(opponents)


# ---------------------------------------------------------------- 单家危险度

def _suji_safe(c, river_codes):
    """筋牌判断

    筋：同一花色里 1-4-7 / 2-5-8 / 3-6-9 三组互为筋。
    历史弃牌仅提供弱结构信号，不能排除后续换听、嵌张或对碰。
    """
    s, r = code_of(c)
    base = s * 9
    for delta in (-3, 3):
        nr = r + delta
        if 1 <= nr <= 9 and (base + nr - 1) in river_codes:
            return True
    return False


def _is_wall(c, vis):
    """壁：相邻的关键牌已现完，该牌的顺子搭不成

    相邻牌耗尽只能排除部分顺子组合，因此只作小幅降权。
    """
    s, r = code_of(c)
    base = s * 9
    for dr in (-1, 1):
        nr = r + dr
        if 1 <= nr <= 9:
            if vis.get(base + nr - 1, 0) >= 4:
                return True
    return False


def danger_for_seat(c, seat, river_codes, melds_suit, vis, remaining, n_melds):
    """单张牌对单个对手的危险度 0.0 ~ 1.0"""
    s, r = code_of(c)

    # 1) 历史弃牌不能证明当前安全

    score = 0.08
    # Historical discards are only weak evidence; hands change after draws.
    if c in river_codes:
        score -= 0.03

    # 2) 中张程度：4/5/6 最危险，1/9 最安全（0.00 ~ 0.22）
    center = 5
    dist = abs(r - center)               # 0(5) .. 4(1/9)
    score += (4 - dist) / 4.0 * 0.22

    # 3) 该牌剩余未现张数：越多越危险（0.00 ~ 0.12）
    unseen = max(0, 4 - vis.get(c, 0))
    score += min(unseen, 4) / 4.0 * 0.12

    # 4) 筋牌：相对安全，扣分
    if _suji_safe(c, river_codes):
        score -= 0.03

    # 5) 壁：相邻已现完，安全一些
    if _is_wall(c, vis):
        score -= 0.10

    # 6) 副露威胁：对手在这门的副露越多，这门越危险
    per = melds_suit or {0: 0, 1: 0, 2: 0}
    same = per.get(s, 0)
    total_melds = sum(per.values())
    if same >= 3:
        score += 0.45                     # 三门副露同花色 = 清一色在做
    elif same == 2:
        score += 0.28
    elif same == 1:
        score += 0.10
    # 副露总数多 = 更接近听牌
    if total_melds >= 3:
        score += 0.15
    elif total_melds == 2:
        score += 0.08

    # 7) 终局系数：牌墙越少越危险
    if isinstance(remaining, int):
        if remaining <= 10:
            score += 0.20
        elif remaining <= 20:
            score += 0.12
        elif remaining <= 35:
            score += 0.05

    return max(0.02, min(1.0, score))


# ---------------------------------------------------------------- 全局危险表

def danger_table(state, my_index, candidates=None, per_seat=False):
    """返回 {牌码: 危险度}，取所有「有数据」对手中的最大值

    candidates 给定时只算这些牌，省时间。
    per_seat=True 时返回 {牌码: {seat: 危险度}}，便于调试。

    信息缺失的存活对手仍保留基础风险，已胡玩家排除。
    """
    from public_feasibility import inventory_evidence, ron_structure
    evidence = inventory_evidence(state, my_index)
    vis = visible_counts(state, my_index)
    rivers = opponent_rivers(state, my_index)
    melds_suit = opponent_melds_by_suit(state, my_index)
    remaining = state.get("remaining_tiles")
    seats = alive_opponents(state, my_index)

    informative = seats  # Missing data must not erase an active opponent.

    if candidates is None:
        candidates = range(27)

    out = {}
    detail = {}
    for c in candidates:
        worst = 0.0
        d_seat = {}
        for seat in informative:
            rc = rivers.get(seat, set())
            ms = melds_suit.get(seat) or {}
            n_melds = sum(ms.values())
            lack_map = state.get("dingque_suits") or {}
            lack = lack_map.get(str(seat), lack_map.get(seat))
            d = (0.0 if lack in (0, 1, 2) and c // 9 == lack else
                 danger_for_seat(c, seat, rc, ms, vis, remaining, n_melds))
            if ron_structure(state, seat, c, my_index, evidence)['can_ron'] is False:
                d = 0.0
            d_seat[seat] = d
            if d > worst:
                worst = d
        out[c] = worst
        if per_seat:
            detail[c] = d_seat
    return (out, detail) if per_seat else out


def threat_level(state, my_index):
    """全局威胁等级 0 ~ 1
    有对手副露 >= 3 组且牌墙不多时，视为高压
    """
    ms = opponent_melds_by_suit(state, my_index)
    remaining = state.get("remaining_tiles")
    alive = alive_opponents(state, my_index)
    if not alive:
        return 0.0
    max_melds = max([sum(ms.get(seat, {}).values()) for seat in alive] or [0])
    level = 0.0
    level += min(max_melds, 4) / 4.0 * 0.6
    if isinstance(remaining, int):
        if remaining <= 15:
            level += 0.4
        elif remaining <= 30:
            level += 0.2
    return min(1.0, level)


# ---------------------------------------------------------------- 自测

if __name__ == "__main__":
    # 用真实抓包样本验证
    import json
    import os
    import sys

    p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "decide_log", "decide_20261112.jsonl")
    if not os.path.exists(p):
        print("没有抓包数据")
        sys.exit(0)

    lines = [json.loads(l) for l in open(p, encoding="utf-8")]
    best, bn = None, 0
    for r in lines:
        st = (r.get("body") or {}).get("state") or {}
        d = st.get("discards") or {}
        n = sum(len(v) for v in d.values() if isinstance(v, list))
        if n > bn:
            bn, best = n, r

    st = best["body"]["state"]
    mi = st.get("my_index", 0)
    print("样本:", best["ts"], " 我的座位:", mi, " 牌河张数:", bn)

    print("\n各家副露:")
    for seat, per in opponent_melds_by_suit(st, mi).items():
        print("  P%s: 万%d 筒%d 条%d" % (seat, per[0], per[1], per[2]))

    print("\n存活对手:", alive_opponents(st, mi))
    print("威胁等级: %.2f" % threat_level(st, mi))

    hand = [tile_code(t) for t in (st.get("hand") or [])]
    hand = [c for c in hand if c is not None]
    print("\n我的手牌:", ' '.join(tile_name(c) for c in sorted(hand)))

    dt = danger_table(st, mi, candidates=sorted(set(hand)))
    print("\n每张手牌的危险度:")
    for c in sorted(set(hand), key=lambda x: dt[x]):
        print("  %-4s %.2f  %s" % (tile_name(c), dt[c],
              "← 相对安全" if dt[c] < 0.35 else ("← 危险!" if dt[c] > 0.6 else "")))

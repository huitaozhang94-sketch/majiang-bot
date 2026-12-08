# -*- coding: utf-8 -*-
"""
net_profit_v2.py — 含对手威胁的净收益模型

改进点（相比 net_profit_real.py）：
    1. 用日志真实的 max_opp_tenpai 替代假设的点炮率
    2. 加入「对手先胡，我白搭」的损失项：
           被抢先概率 = 1 - (1 - opp_tenpai)^剩余圈数
           被抢先时损失 = 对手胡牌的倍数（保守估 4 倍）
    3. 点炮损失用真实 threat_level 而非固定值

每把净收益：
    EV = P(我胡) × 我的倍数
       - P(对手先胡) × 对手倍数
       - P(我点炮) × 点炮倍数

用法：
    python net_profit_v2.py pool_all.json --base-yuan 1
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import ev_model as EV
import win_model as WM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--base-yuan", type=float, default=1.0)
    ap.add_argument("--target", type=float, default=100.0)
    ap.add_argument("--hands", type=int, default=16)
    ap.add_argument("--opp-mult", type=float, default=4.0,
                    help="对手胡牌平均倍数（保守估 4 倍）")
    a = ap.parse_args()

    import decider

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)

    by_min = {}
    for item in (pool.get("ready") or []):
        ts = item.get("ts") or ""
        by_min[(item.get("day"), ts[:16])] = item

    rows = []
    for key, item in by_min.items():
        body = item.get("body")
        if not body:
            continue
        st = body.get("state") or {}
        remain = st.get("remaining_tiles")
        if not isinstance(remain, int):
            continue
        try:
            resp = decider.decide_state(body)
        except Exception:
            continue
        an = resp.get("analysis") or {}
        cands = [c for c in (an.get("decision_candidates") or [])
                 if c.get("shanten") == 0 and c.get("win_prob")]
        if not cands:
            continue
        pick = max(cands, key=lambda c: (c.get("score") or 0))

        # 真实对手威胁
        opp_tenpai = an.get("max_opp_tenpai")
        if opp_tenpai is None:
            opp_tenpai = 0.31          # 日志中位数
        threat = an.get("threat_level")
        if threat is None:
            threat = 0.36

        outs = pick.get("live_outs") or 0
        wv = pick.get("wait_value") or 0
        avg_mult = min((wv / outs) if outs else 1.0, EV.MULTIPLIER_CAP)

        # 剩余圈数：每人还能摸 remain//4 次
        draws = max(1, remain // 4)
        pool_left = max(10, remain)

        # 用完整模型重算我的胡出概率（自摸+点炮）
        p_mine = WM.win_probability(outs, pool_left, draws,
                                    deal_in_discount=0.30)

        # 对手先胡概率：3 家，每家 tenpai 概率，剩余圈数内
        p_opp_first = 1.0 - (1.0 - min(0.95, opp_tenpai)) ** min(draws, 8)

        # 点炮：我看似安全的选择仍有风险
        p_dealin = threat * 0.25        # 威胁等级 × 每把实际点炮基准

        my_income = p_mine * (1.0 - p_opp_first * 0.6) * avg_mult
        opp_loss = p_opp_first * a.opp_mult
        dealin_loss = p_dealin * 6.0

        net = my_income - opp_loss * 0.35 - dealin_loss

        rows.append({
            "ts": item.get("ts"),
            "outs": outs, "avg_mult": avg_mult, "draws": draws,
            "p_mine": p_mine, "p_opp": p_opp_first, "p_dealin": p_dealin,
            "income": my_income, "opp_loss": opp_loss * 0.35,
            "dealin": dealin_loss, "net": net,
        })

    n = len(rows)
    if not n:
        print("无可用局面")
        return 1

    per_hand = statistics.mean(r["net"] for r in rows)
    round_net = per_hand * a.hands

    print("=" * 78)
    print("净收益模型 v2（含对手威胁）  底分 %.2f 元/倍  一局 %d 把"
          % (a.base_yuan, a.hands))
    print("=" * 78)
    print("样本 %d 把" % n)
    print()
    print("  %-24s %-12s" % ("指标", "均值"))
    print("  " + "-" * 40)
    for k, label in (("p_mine", "我的胡出概率"),
                     ("p_opp", "对手先胡概率"),
                     ("p_dealin", "我点炮概率"),
                     ("outs", "听口活张"),
                     ("avg_mult", "胡出倍数")):
        print("  %-24s %-12s" % (label, "%.3f" % statistics.mean(r[k] for r in rows)))
    print()
    print("  %-24s %-12s" % ("期望收入", "%.4f 倍" % statistics.mean(r["income"] for r in rows)))
    print("  %-24s %-12s" % ("对手抢先损失", "-%.4f 倍" % statistics.mean(r["opp_loss"] for r in rows)))
    print("  %-24s %-12s" % ("点炮损失", "-%.4f 倍" % statistics.mean(r["dealin"] for r in rows)))
    print("  " + "-" * 40)
    print("  %-24s %-12s" % ("每把净收益", "%.4f 倍 = %.4f 元"
                              % (per_hand, per_hand * a.base_yuan)))
    print("  %-24s %-12s" % ("一局（%d把）" % a.hands,
                              "%.2f 元" % (round_net * a.base_yuan)))
    print()

    y = round_net * a.base_yuan
    print("=" * 52)
    print("目标 %.0f 元：" % a.target)
    if y >= a.target:
        print("  1 局达标（%.2f 元）" % y)
    elif y > 0:
        rounds = a.target / y
        print("  需 %.1f 局（每局 %.2f 元）" % (rounds, y))
        print("  或底分 %.2f 元/倍时 1 局达标" % (a.base_yuan * rounds))
    else:
        print("  每局亏损 %.2f 元，模型下无法达标" % y)
    print("=" * 52)

    if y > 0:
        print()
        print("不同底分：")
        for by in (0.5, 1.0, 2.0, 5.0):
            v = round_net * by
            print("  底分 %.1f 元/倍 -> 每局 %+.2f 元 -> 需 %.1f 局"
                  % (by, v, a.target / v if v > 0 else float('inf')))
    return 0


if __name__ == "__main__":
    sys.exit(main())
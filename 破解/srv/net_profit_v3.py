# -*- coding: utf-8 -*-
"""
net_profit_v3.py — 最终净收益模型（逐轮竞速）

口径：
    每把 = 一手牌从「我已听牌」到「有人胡/流局」
    用 race_model 逐轮竞速算三家各自的胜率
    我的净期望 = P(我胡)×我的倍数 - P(对手胡)×对手倍数 - P(我点炮)×点炮赔付

    点炮已包含在竞速里（对手打出的牌命中我 → 我点炮胡）
    另有一项独立损失：我打出的牌被对手点炮胡（这个由 threat 与 my discard 风险决定，
    竞速模型里已用 ron_discount 体现）

用法：
    python net_profit_v3.py pool_all.json --base-yuan 1 --hands 16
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
import race_model as RM


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--base-yuan", type=float, default=1.0)
    ap.add_argument("--target", type=float, default=100.0)
    ap.add_argument("--hands", type=int, default=16)
    ap.add_argument("--opp-mult", type=float, default=4.0)
    ap.add_argument("--deal-in-discount", type=float, default=0.30)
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
        if not isinstance(remain, int) or remain <= 0:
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
        outs = pick.get("live_outs") or 0
        wv = pick.get("wait_value") or 0
        avg_mult = min((wv / outs) if outs else 1.0, EV.MULTIPLIER_CAP)

        # 对手听牌概率：从分析里的 opponents 逐家取
        opps = an.get("opponents") or {}
        tenpai = []
        for seat, info in opps.items():
            if isinstance(info, dict):
                t = info.get("tenpai")
                if isinstance(t, (int, float)):
                    tenpai.append(float(t))
        if not tenpai:
            m = an.get("max_opp_tenpai")
            tenpai = [float(m or 0.31)] * 3

        # ⚠ pool 是「我视角未见牌总数」，不是牌墙剩余张数。
        # 牌墙 remain=28 只是还没摸的；对手手牌 39 张 + 牌墙 28 张 = 未见 67 张。
        # 用 remain 当 pool 会把命中率放大 2~3 倍（4/28=14% vs 4/94=4.3%）。
        try:
            import decision_value as V
            hand_codes = [(t.get("suit", 0) * 9 + t.get("rank", 1) - 1)
                          for t in (st.get("hand") or [])]
            vis = V.inventory(hand_codes, st)
            pool_left = sum(max(0, 4 - vis.get(c, 0)) for c in range(27))
        except Exception:
            pool_left = 67
        if pool_left <= 0:
            pool_left = max(20, remain)
        r = RM.simulate_hand(outs, pool_left, avg_mult, tenpai,
                             opp_mult=a.opp_mult, tiles_left=remain,
                             deal_in_discount=a.deal_in_discount)

        rows.append({
            "ts": item.get("ts"),
            "outs": outs, "mult": avg_mult, "remain": remain,
            "tenpai_avg": statistics.mean(tenpai),
            **r,
        })

    n = len(rows)
    if not n:
        print("无可用局面")
        return 1

    per_hand = statistics.mean(r["net"] for r in rows)
    round_net = per_hand * a.hands

    print("=" * 78)
    print("净收益 v3（逐轮竞速）  底分 %.2f 元/倍  一局 %d 把"
          % (a.base_yuan, a.hands))
    print("=" * 78)
    print("样本 %d 把   平均剩余 %d 张   平均听口 %.2f 张   平均倍数 %.2f"
          % (n, statistics.mean(r["remain"] for r in rows),
             statistics.mean(r["outs"] for r in rows),
             statistics.mean(r["mult"] for r in rows)))
    print()
    print("  %-26s %-12s" % ("指标", "均值"))
    print("  " + "-" * 42)
    for k, label in (("p_i_win", "我胡概率"),
                     ("p_opp_win", "对手胡概率"),
                     ("p_draw", "流局概率"),
                     ("tenpai_avg", "对手平均听牌概率")):
        print("  %-26s %-12.4f" % (label, statistics.mean(r[k] for r in rows)))
    print("  " + "-" * 42)
    print("  %-26s %-12.4f 倍" % ("我的期望收入", statistics.mean(r["ev_i"] for r in rows)))
    print("  %-26s %-12.4f 倍" % ("对手胡损失", statistics.mean(r["ev_opp"] for r in rows)))
    print("  " + "-" * 42)
    print("  %-26s %-12s" % ("每把净收益",
                              "%.4f 倍 = %.4f 元" % (per_hand, per_hand * a.base_yuan)))
    print("  %-26s %-12s" % ("一局（%d把）" % a.hands,
                              "%.2f 元" % (round_net * a.base_yuan)))
    print()

    y = round_net * a.base_yuan
    print("=" * 54)
    print("目标 %.0f 元：" % a.target)
    if y >= a.target:
        print("  ✓ 1 局达标（%.2f 元）" % y)
    elif y > 0:
        rounds = a.target / y
        print("  每局 %.2f 元，需 %.1f 局" % (y, rounds))
        print("  底分 %.2f 元/倍时可 1 局达标" % (a.base_yuan * rounds))
    else:
        print("  每局 %.2f 元（亏损）" % y)
    print("=" * 54)

    if y > 0:
        print()
        print("底分敏感性：")
        for by in (0.5, 1.0, 2.0, 3.0, 5.0):
            v = round_net * by
            print("  %.1f 元/倍 -> %+.2f 元/局 -> 需 %.1f 局"
                  % (by, v, a.target / v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
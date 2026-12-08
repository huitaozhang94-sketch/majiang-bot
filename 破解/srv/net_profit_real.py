# -*- coding: utf-8 -*-
"""
net_profit_real.py — 按「真实胡牌收益」口径算净收益

前面 net_profit.py 算的是「已听牌那一刻的瞬时 EV」，偏小，因为：
    - 只算了「接下来 3~6 次摸牌内胡出」的概率
    - 没有算「这一局最终胡了没有、胡了多少倍」

本脚本用更贴近真实的口径：
    每局 = 从听牌到胡出（或流局）
    胡出概率 P（该局所有摸牌机会）
    胡出时平均倍数 M
    该局期望 = P × M × base_yuan
    一局（4 人）打 16 把，净收益 = Σ(每把期望) - Σ(点炮损失)

点炮损失估算：
    用 danger 平均风险 × 典型赔付（按对手平均倍数）

用法：
    python net_profit_real.py pool_all.json --base-yuan 1 --hands 16
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import ev_model as EV


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--base-yuan", type=float, default=1.0)
    ap.add_argument("--target", type=float, default=100.0)
    ap.add_argument("--hands", type=int, default=16, help="一局打几把")
    ap.add_argument("--deal-in-rate", type=float, default=0.12,
                    help="点炮率（每把）")
    ap.add_argument("--deal-in-mult", type=float, default=8.0,
                    help="点炮平均赔付倍数")
    a = ap.parse_args()

    import decider

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)

    # 每把：取该把最后一个已听牌局面（最接近胡牌时点）
    by_min = {}
    for item in (pool.get("ready") or []):
        ts = item.get("ts") or ""
        key = (item.get("day"), ts[:16])
        by_min[key] = item

    hands = []
    for key, item in by_min.items():
        body = item.get("body")
        if not body:
            continue
        st = body.get("state") or {}
        remain = st.get("remaining_tiles")
        if not isinstance(remain, int):
            remain = 30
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
        wp = pick.get("win_prob") or 0
        outs = pick.get("live_outs") or 0
        wv = pick.get("wait_value") or 0
        avg_mult = (wv / outs) if outs else 1.0
        hands.append({
            "ts": item.get("ts"),
            "remain": remain,
            "win_prob": wp,
            "avg_mult": min(avg_mult, EV.MULTIPLIER_CAP),
            "ev": EV.score_ready_candidate(wp, outs, wv),
        })

    n = len(hands)
    if not n:
        print("无可用局面")
        return 1

    ev_sum = sum(h["ev"] for h in hands)
    wp_avg = sum(h["win_prob"] for h in hands) / n
    mult_avg = sum(h["avg_mult"] for h in hands) / n

    per_hand_ev = ev_sum / n
    per_hand_dealin = a.deal_in_rate * a.deal_in_mult
    per_hand_net = per_hand_ev - per_hand_dealin
    per_round_net = per_hand_net * a.hands

    print("=" * 78)
    print("真实口径净收益  底分 %.2f 元/倍  一局 %d 把" % (a.base_yuan, a.hands))
    print("=" * 78)
    print("样本把手 %d" % n)
    print()
    print("  每把平均胡出概率       %.1f%%" % (wp_avg * 100))
    print("  每把平均胡出倍数       %.2f 倍" % mult_avg)
    print("  每把期望收入           %.4f 倍 = %.4f 元"
          % (per_hand_ev, per_hand_ev * a.base_yuan))
    print("  每把点炮损失           %.4f 倍 = %.4f 元"
          % (per_hand_dealin, per_hand_dealin * a.base_yuan))
    print("  每把净收益             %.4f 倍 = %.4f 元"
          % (per_hand_net, per_hand_net * a.base_yuan))
    print()
    print("  ★ 一局（%d把）净收益   %.2f 元" % (a.hands, per_round_net * a.base_yuan))

    need_rounds = a.target / max(1e-9, per_round_net * a.base_yuan)
    print()
    print("=" * 52)
    print("目标 %.0f 元：" % a.target)
    if per_round_net * a.base_yuan >= a.target:
        print("  1 局即达标（%.2f 元）" % (per_round_net * a.base_yuan))
    else:
        print("  需要 %.1f 局" % need_rounds)
        print("  或底分提到 %.2f 元/倍" % (a.base_yuan * need_rounds))
    print("=" * 52)

    # 敏感性：不同底分
    print()
    print("不同底分下的局收益：")
    for by in (0.5, 1.0, 2.0, 5.0):
        v = per_round_net * by
        print("  底分 %.1f 元/倍 -> 每局 %.2f 元  ->  需 %.1f 局到 %.0f 元"
              % (by, v, a.target / max(1e-9, v), a.target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
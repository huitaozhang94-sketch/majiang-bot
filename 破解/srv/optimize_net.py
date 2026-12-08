# -*- coding: utf-8 -*-
"""
optimize_net.py — 用竞速净收益模型扫描参数，找最赚钱的配置

为什么要用净收益扫描（而不是之前的 EV 最优率）：
    EV 最优率只看「我胡得多不多」，不看「我点炮多不多」。
    防守权重调低 → 胡得凶但点炮多，净收益可能反而下降。
    只有用「我胡收入 - 对手胡损失 - 我点炮损失」才能找到真正的平衡点。

扫描维度：
    WQ_READY_PRESSURE_WEIGHT   点炮压力权重（0 = 完全不防，1 = 重防）

打分：
    per_hand_net = mean(我胡EV - 对手胡损失)   ← 越大越好

用法：
    python optimize_net.py pool_all.json --base-yuan 1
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


def collect_items(pool):
    """把已听牌局面按分钟归并，每把取最后一条"""
    by_min = {}
    for item in (pool.get("ready") or []):
        ts = item.get("ts") or ""
        by_min[(item.get("day"), ts[:16])] = item
    return list(by_min.values())


def eval_params(items, params, base_yuan=1.0, opp_mult=4.0,
                deal_in_discount=0.30):
    import decider
    import decision_value as V
    for k, v in params.items():
        if hasattr(decider, k):
            setattr(decider, k, float(v))

    nets = []
    errs = 0
    for item in items:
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
            errs += 1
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

        opps = an.get("opponents") or {}
        tenpai = [float(info.get("tenpai"))
                  for info in opps.values()
                  if isinstance(info, dict) and isinstance(info.get("tenpai"), (int, float))]
        if not tenpai:
            m = an.get("max_opp_tenpai")
            tenpai = [float(m or 0.31)] * 3

        try:
            hand_codes = [(t.get("suit", 0) * 9 + t.get("rank", 1) - 1)
                          for t in (st.get("hand") or [])]
            vis = V.inventory(hand_codes, st)
            pool_left = sum(max(0, 4 - vis.get(c, 0)) for c in range(27))
        except Exception:
            pool_left = 67

        r = RM.simulate_hand(outs, pool_left, avg_mult, tenpai,
                             opp_mult=opp_mult, tiles_left=remain,
                             deal_in_discount=deal_in_discount)
        nets.append(r["net"])

    if not nets:
        return None
    return {
        "n": len(nets),
        "err": errs,
        "net_per_hand": statistics.mean(nets),
        "net_yuan": statistics.mean(nets) * base_yuan,
        "net_round": statistics.mean(nets) * base_yuan * 16,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--base-yuan", type=float, default=1.0)
    ap.add_argument("--values", default="0.0,0.15,0.30,0.45,0.60,0.80,1.0")
    a = ap.parse_args()

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)
    items = collect_items(pool)
    print("归并后 %d 把" % len(items))
    print()
    print("扫描 WQ_READY_PRESSURE_WEIGHT（点炮压力权重）")
    print("%-10s %-10s %-14s %-14s %-10s"
          % ("权重", "样本", "每把净(倍)", "每把净(元)", "每局净(元)"))
    print("-" * 62)

    rows = []
    for v in [float(x) for x in a.values.split(",")]:
        r = eval_params(items, {"WQ_READY_PRESSURE_WEIGHT": v},
                        a.base_yuan)
        if r is None:
            print("%-10.2f 无数据" % v)
            continue
        rows.append((v, r))
        print("%-10.2f %-10d %-14.4f %-14.4f %-10.2f"
              % (v, r["n"], r["net_per_hand"], r["net_yuan"], r["net_round"]))

    if not rows:
        return 1
    print()
    best = max(rows, key=lambda x: x[1]["net_per_hand"])
    print("=" * 62)
    print("最优权重 %.2f   每把净 %.4f 倍 = %.4f 元   每局 %.2f 元"
          % (best[0], best[1]["net_per_hand"], best[1]["net_yuan"],
             best[1]["net_round"]))
    print("=" * 62)

    # 达到 100 元所需局数
    y = best[1]["net_round"]
    if y > 0:
        print("\n目标 100 元：")
        print("  需 %.1f 局（每局 %.2f 元）" % (100.0 / y, y))
        for by in (1.0, 2.0, 3.0, 5.0):
            v = best[1]["net_per_hand"] * by * 16
            print("  底分 %.1f 元/倍 -> 每局 %+.2f 元 -> 需 %.1f 局"
                  % (by, v, 100.0 / v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
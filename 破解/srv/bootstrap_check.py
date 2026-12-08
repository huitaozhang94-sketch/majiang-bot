# -*- coding: utf-8 -*-
"""
bootstrap_check.py — 用 bootstrap 判断参数差异是否显著

为什么需要：
    564 个 sample 上 dead% 差 2~3 个百分点，可能只是抽样噪声。
    直接选「数字最小」的会过拟合到这批日志。

做法：
    1. 对每个 fan_power 收集每个样本的结果（是否 dead、活口数、win_prob）
    2. 对样本做 2000 次有放回重采样
    3. 每次重采样算出各 fan_power 的指标
    4. 比较：A 优于 B 的重采样比例 = 置信度
       >= 0.95 才算显著差异

用法：
    python bootstrap_check.py pool_all.json --iters 800
"""
import argparse
import json
import random
import statistics
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))


def per_sample(cases, params):
    """返回每个样本的 (dead, outs, wp)，与 cases 顺序对应"""
    import decider
    for k, v in params.items():
        if hasattr(decider, k):
            setattr(decider, k, v)
    out = []
    for item in cases:
        body = item.get("body")
        if not body:
            out.append(None)
            continue
        try:
            resp = decider.decide_state(body)
        except Exception:
            out.append(None)
            continue
        an = resp.get("analysis") or {}
        cands = sorted(an.get("decision_candidates") or [],
                       key=lambda x: -(x.get("score") or 0))
        if not cands or cands[0].get("shanten") != 0:
            out.append(None)
            continue
        p = cands[0]
        outs = p.get("live_outs") or 0
        out.append((1 if outs <= 2 else 0, outs, p.get("win_prob")))
    return out


def agg(samples, idx):
    dead = tot = 0
    outs_sum = 0.0
    wp_sum = 0.0
    wp_n = 0
    for i in idx:
        v = samples[i]
        if v is None:
            continue
        d, o, w = v
        tot += 1
        dead += d
        outs_sum += o
        if w is not None:
            wp_sum += w
            wp_n += 1
    if not tot:
        return None
    return {
        "n": tot,
        "dead_pct": 100.0 * dead / tot,
        "avg_outs": outs_sum / tot,
        "avg_wp": wp_sum / wp_n if wp_n else 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--iters", type=int, default=800)
    ap.add_argument("--powers", default="1.0,0.7,0.5,0.35,0.2")
    ap.add_argument("--seed", type=int, default=20261122)
    a = ap.parse_args()

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)
    cases = pool.get("ready") or []
    print("已听牌样本: %d" % len(cases))
    if len(cases) < 100:
        print("样本太少，结论不可靠")
        return 1

    powers = [float(x) for x in a.powers.split(",")]
    samples = {}
    for p in powers:
        print("  跑 fan_power=%.2f ..." % p, end="", flush=True)
        samples[p] = per_sample(cases, {"WQ_FAN_POWER": p})
        r = agg(samples[p], range(len(cases)))
        print("  dead=%.2f%% outs=%.2f wp=%.4f"
              % (r["dead_pct"], r["avg_outs"], r["avg_wp"]))

    print()
    print("bootstrap %d 次..." % a.iters)
    rng = random.Random(a.seed)
    n = len(cases)
    boot = {p: [] for p in powers}
    for _ in range(a.iters):
        idx = [rng.randrange(n) for _ in range(n)]
        for p in powers:
            r = agg(samples[p], idx)
            if r:
                boot[p].append(r)

    print()
    print("%-8s %-26s %-26s %s"
          % ("fan_pow", "dead% (均值 [95%CI])", "avg_outs (均值 [95%CI])", "avg_wp"))
    print("-" * 88)
    summary = {}
    for p in powers:
        rows = boot[p]
        dp = sorted(x["dead_pct"] for x in rows)
        ao = sorted(x["avg_outs"] for x in rows)
        wp = statistics.mean(x["avg_wp"] for x in rows)
        lo, hi = dp[int(len(dp) * .025)], dp[int(len(dp) * .975)]
        alo, ahi = ao[int(len(ao) * .025)], ao[int(len(ao) * .975)]
        summary[p] = {"dead_pct": statistics.mean(dp), "dead_ci": (lo, hi),
                      "avg_outs": statistics.mean(ao), "outs_ci": (alo, ahi),
                      "avg_wp": wp}
        print("%-8.2f %-26s %-26s %.4f"
              % (p, "%.2f [%.2f, %.2f]" % (statistics.mean(dp), lo, hi),
                 "%.2f [%.2f, %.2f]" % (statistics.mean(ao), alo, ahi), wp))

    # 两两比较：A 的 dead% 低于 B 的比例
    print()
    print("两两优于概率（P(A.dead < B.dead)，>=0.95 才算显著）")
    print("%-10s %-10s %-10s %-8s" % ("A", "B", "P(A优)", "显著?"))
    print("-" * 44)
    for i, pa in enumerate(powers):
        for pb in powers[i + 1:]:
            win = sum(1 for r in range(a.iters)
                      if boot[pa][r]["dead_pct"] < boot[pb][r]["dead_pct"])
            pwin = win / a.iters
            sig = "是" if (pwin >= .95 or pwin <= .05) else "否"
            print("%-10.2f %-10.2f %-10.3f %-8s" % (pa, pb, pwin, sig))

    print()
    best = min(powers, key=lambda p: summary[p]["dead_pct"])
    print("bootstrap 均值最优: fan_power=%.2f  dead=%.2f%%"
          % (best, summary[best]["dead_pct"]))
    ci = summary[best]["dead_ci"]
    print("  95%% 置信区间: [%.2f, %.2f]%%" % ci)
    # 与旧行为的差距是否显著
    old = 1.0
    if old in summary:
        win = sum(1 for r in range(a.iters)
                  if boot[best][r]["dead_pct"] < boot[old][r]["dead_pct"])
        print("  P(%.2f 优于旧 1.0) = %.3f  %s"
              % (best, win / a.iters, "显著" if win / a.iters >= .95 else "不显著"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
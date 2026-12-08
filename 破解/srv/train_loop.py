# -*- coding: utf-8 -*-
"""
train_loop.py — 用真实局面池做参数搜索，迭代优化

流程：
    1. 读 pool（trainpool.py 产出）
    2. 对每组参数，在 ready 池上重跑决策
    3. 打分：活口<=2 占比低 + 平均活口高 + 平均 win_prob 高
    4. 输出排序表，给出最优参数组合

打分公式（越小越好）：
    score = dead_pct * 3.0
          - avg_outs  * 0.6
          - avg_wp    * 20.0
          + err_rate  * 50.0

用法：
    python train_loop.py pool_1121_1122.json
    python train_loop.py pool_1121_1122.json --grid
"""
import argparse
import itertools
import json
import os
import statistics
import sys
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))


def load_pool(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def score_result(r):
    return (r["dead_pct"] * 3.0
            - r["avg_outs"] * 0.6
            - r["avg_wp"] * 20.0
            + r["err_rate"] * 50.0)


def eval_params(cases, params, timeout_fallback=True):
    import decider
    # 应用参数
    for k, v in params.items():
        if hasattr(decider, k):
            setattr(decider, k, v)

    dead = 0
    outs = []
    wps = []
    errs = 0
    ms = []
    relax = 0
    n = 0
    for item in cases:
        body = item.get("body")
        if not body:
            continue
        t0 = perf_counter()
        try:
            resp = decider.decide_state(body)
        except Exception:
            errs += 1
            continue
        ms.append((perf_counter() - t0) * 1000)
        n += 1
        an = resp.get("analysis") or {}
        if (an.get("wait_quality") or {}).get("relaxed"):
            relax += 1
        cands = sorted(an.get("decision_candidates") or [],
                       key=lambda x: -(x.get("score") or 0))
        if not cands:
            continue
        pick = cands[0]
        if pick.get("shanten") != 0:
            continue
        o = pick.get("live_outs") or 0
        outs.append(o)
        if o <= 2:
            dead += 1
        wp = pick.get("win_prob")
        if wp is not None:
            wps.append(wp)

    ms.sort()
    r = {
        "n": n,
        "err": errs,
        "err_rate": errs / max(1, n + errs),
        "ready": len(outs),
        "dead": dead,
        "dead_pct": 100.0 * dead / max(1, len(outs)),
        "avg_outs": statistics.mean(outs) if outs else 0.0,
        "avg_wp": statistics.mean(wps) if wps else 0.0,
        "relax": relax,
        "ms_p50": ms[len(ms) // 2] if ms else 0.0,
        "ms_p95": ms[int(len(ms) * .95)] if ms else 0.0,
    }
    r["score"] = score_result(r)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--grid", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--split", action="store_true")
    a = ap.parse_args()

    pool = load_pool(a.pool)
    cases = pool.get("ready") or []
    near = pool.get("near") or []
    if a.limit:
        cases = cases[:a.limit]

    # 训练/验证切分：奇偶交替，保证两半分布一致
    if a.split:
        train = [c for i, c in enumerate(cases) if i % 2 == 0]
        valid = [c for i, c in enumerate(cases) if i % 2 == 1]
        print("切分: train=%d  valid=%d" % (len(train), len(valid)))
    else:
        train = valid = cases
    print("=" * 78)
    print("训练池：ready=%d  near=%d  （本次用 %d 个 ready）"
          % (len(pool.get("ready") or []), len(near), len(cases)))
    print("=" * 78)

    if a.grid:
        grid = []
        for fp in (1.0, 0.7, 0.5, 0.35, 0.2, 0.0):
            for margin in (1.15, 1.25, 1.4):
                grid.append({"WQ_FAN_POWER": fp,
                             "_margin": margin})
        combos = grid
    else:
        combos = [{"WQ_FAN_POWER": 1.0},
                  {"WQ_FAN_POWER": 0.7},
                  {"WQ_FAN_POWER": 0.5},
                  {"WQ_FAN_POWER": 0.35},
                  {"WQ_FAN_POWER": 0.2},
                  {"WQ_FAN_POWER": 0.0}]

    rows = []
    for params in combos:
        p = dict(params)
        margin = p.pop("_margin", None)
        t0 = perf_counter()
        r = eval_params(train, p)
        r["params"] = params
        r["elapsed"] = perf_counter() - t0
        if a.split:
            r["valid"] = eval_params(valid, p)
        rows.append(r)
        v = r.get("valid")
        print("  fan_power=%-4s -> train dead %.2f%% outs %.2f wp %.4f score %.3f%s"
              % (params.get("WQ_FAN_POWER"),
                 r["dead_pct"], r["avg_outs"], r["avg_wp"], r["score"],
                 ("   | valid dead %.2f%% outs %.2f score %.3f"
                  % (v["dead_pct"], v["avg_outs"], v["score"])) if v else ""))

    rows.sort(key=lambda x: x["score"])
    print()
    print("=" * 78)
    print("排名（score 越小越好）")
    print("=" * 78)
    print("%-6s %-8s %-10s %-10s %-10s %-8s %-8s"
          % ("rank", "fan_pow", "dead%", "avg_outs", "avg_wp", "score", "ms_p95"))
    for i, r in enumerate(rows, 1):
        print("%-6d %-8s %-10.2f %-10.2f %-10.4f %-8.3f %-8.0f"
              % (i, r["params"].get("WQ_FAN_POWER"),
                 r["dead_pct"], r["avg_outs"], r["avg_wp"],
                 r["score"], r["ms_p95"]))

    best = rows[0]
    print()
    print("最优：fan_power=%s   score=%.3f"
          % (best["params"].get("WQ_FAN_POWER"), best["score"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
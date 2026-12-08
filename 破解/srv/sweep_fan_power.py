# -*- coding: utf-8 -*-
"""
sweep_fan_power.py — 扫描 WQ_FAN_POWER，找「活口<=2 占比最低」的取值

判据（按优先级）：
    1. 活口<=2 的占比最低（能不能胡出来）
    2. 平均活口最高
    3. 平均 win_prob 最高

用法：
    python sweep_fan_power.py 20261121 [--sample 400]
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

LOG_DIR = os.path.join(HERE, "decide_log")


def collect(day, sample):
    """收集已听牌出牌局面（同一手牌只留一条，避免重复）"""
    path = os.path.join(LOG_DIR, "decide_%s.jsonl" % day)
    seen = set()
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            resp = d.get("response") or {}
            an = resp.get("analysis") or {}
            if an.get("shanten") != 0 or resp.get("action_type") != "discard":
                continue
            st = (d.get("body") or {}).get("state") or {}
            hand = st.get("hand") or []
            if not hand:
                continue
            key = (tuple((t.get("suit"), t.get("rank")) for t in hand),
                   st.get("dingque_suit"), st.get("remaining_tiles"))
            if key in seen:
                continue
            seen.add(key)
            out.append(d)
            if sample and len(out) >= sample:
                break
    return out


def evaluate(cases, fan_power):
    import decider
    decider.WQ_FAN_POWER = fan_power
    dead = same = better = worse = 0
    outs_sum = 0.0
    n = 0
    for d in cases:
        old = d.get("response") or {}
        oc = sorted((old.get("analysis") or {}).get("decision_candidates") or [],
                    key=lambda x: -(x.get("score") or 0))
        if not oc:
            continue
        try:
            new = decider.decide_state(d["body"])
        except Exception:
            continue
        nc = sorted((new.get("analysis") or {}).get("decision_candidates") or [],
                    key=lambda x: -(x.get("score") or 0))
        if not nc:
            continue
        n += 1
        oo = oc[0].get("live_outs") or 0
        no = nc[0].get("live_outs") or 0
        outs_sum += no
        if no <= 2:
            dead += 1
        if no > oo:
            better += 1
        elif no < oo:
            worse += 1
        else:
            same += 1
    return {"n": n, "dead": dead, "dead_pct": 100.0 * dead / max(1, n),
            "avg_outs": outs_sum / max(1, n),
            "better": better, "worse": worse, "same": same}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day")
    ap.add_argument("--sample", type=int, default=400)
    ap.add_argument("--powers", default="1.0,0.75,0.55,0.45,0.35,0.25,0.15,0.0")
    a = ap.parse_args()

    cases = collect(a.day, a.sample)
    print("已听牌去重局面: %d" % len(cases))
    print()
    print("%-8s %-6s %-10s %-10s %-8s %-8s %-8s" %
          ("幂次", "n", "活<=2占比", "平均活口", "变好", "变差", "持平"))
    print("-" * 70)
    results = []
    for p in a.powers.split(","):
        p = float(p)
        r = evaluate(cases, p)
        results.append((p, r))
        print("%-8.2f %-6d %-10.2f %-10.2f %-8d %-8d %-8d" %
              (p, r["n"], r["dead_pct"], r["avg_outs"],
               r["better"], r["worse"], r["same"]))

    print()
    best = min(results, key=lambda x: (x[1]["dead_pct"], -x[1]["avg_outs"]))
    print("最优幂次: %.2f  (活<=2 占比 %.2f%%, 平均活口 %.2f)"
          % (best[0], best[1]["dead_pct"], best[1]["avg_outs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
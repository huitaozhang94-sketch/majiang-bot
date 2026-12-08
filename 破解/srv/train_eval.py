# -*- coding: utf-8 -*-
"""
train_eval.py — 正确的评判指标：只在「有选择空间」时算对错

为什么改：
    之前用「活口<=2 占比」当指标，但 564 个已听牌样本里，
    手5张/副露3（22个）、剩0~10张（32个）这些牌型活口本来就少，
    选哪个都一样。把它们算进去只会稀释真实信号。

新指标：
    opportunity   有选择空间的局面数（候选>=2，且候选间 win_prob 差 >= 15%）
    regret        在这些局面里，选中项 win_prob 明显低于最优项的次数
    regret_pct    regret / opportunity  ← 越小越好，这是核心指标
    pick_optimal  选中项就是最优项的次数
    total_gain    相比随机选，平均多拿的 win_prob

用法：
    python train_eval.py pool_all.json
    python train_eval.py pool_all.json --param WQ_FAN_POWER=0.7
"""
import argparse
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))


def evaluate(cases, params=None, verbose=False):
    import decider
    if params:
        for k, v in params.items():
            if hasattr(decider, k):
                setattr(decider, k, v)

    st = {
        "n": 0, "err": 0,
        "ready": 0,
        "opportunity": 0,      # 有选择空间
        "regret": 0,           # 选错
        "pick_optimal": 0,     # 选对
        "gains": [],           # 每次相对最优的差距（负数=损失）
        "no_space": 0,         # 没有选择空间，不计入
        "ms": [],
    }
    regrets = []

    for item in cases:
        body = item.get("body")
        if not body:
            continue
        from time import perf_counter
        t0 = perf_counter()
        try:
            resp = decider.decide_state(body)
        except Exception:
            st["err"] += 1
            continue
        st["ms"].append((perf_counter() - t0) * 1000)
        st["n"] += 1

        an = resp.get("analysis") or {}
        cands = an.get("decision_candidates") or []
        if not cands:
            continue
        # 只看已听牌的候选
        ready = [c for c in cands if c.get("shanten") == 0 and c.get("win_prob") is not None]
        if not ready:
            st["no_space"] += 1
            continue
        st["ready"] += 1
        ready.sort(key=lambda x: -(x.get("score") or 0))
        pick = ready[0]
        best_wp = max(c["win_prob"] for c in ready)
        best = next(c for c in ready if c["win_prob"] == best_wp)

        # 选择空间：最优与次优 win_prob 差 >= 15%（相对），否则选哪个都差不多
        wps = sorted((c["win_prob"] for c in ready), reverse=True)
        if len(wps) >= 2 and wps[0] > wps[1] * 1.15:
            st["opportunity"] += 1
            # 选中项是否达到最优的 87%（宽容一点，避免临界抖动）
            if pick["win_prob"] >= best_wp * 0.87:
                st["pick_optimal"] += 1
                st["gains"].append(0.0)
            else:
                st["regret"] += 1
                loss = pick["win_prob"] - best_wp
                st["gains"].append(loss)
                if verbose:
                    regrets.append({
                        "ts": item.get("ts"),
                        "picked": pick["tile"], "picked_wp": pick["win_prob"],
                        "best": best["tile"], "best_wp": best_wp,
                        "pick_outs": pick.get("live_outs"),
                        "best_outs": best.get("live_outs"),
                        "gain_if_better": round(best_wp - pick["win_prob"], 4),
                    })
        else:
            st["no_space"] += 1

    ms = sorted(st["ms"])
    r = {
        "n": st["n"],
        "err": st["err"],
        "ready": st["ready"],
        "opportunity": st["opportunity"],
        "regret": st["regret"],
        "pick_optimal": st["pick_optimal"],
        "regret_pct": (100.0 * st["regret"] / st["opportunity"]
                       if st["opportunity"] else 0.0),
        "accuracy_pct": (100.0 * st["pick_optimal"] / st["opportunity"]
                         if st["opportunity"] else 0.0),
        "avg_gain": statistics.mean(st["gains"]) if st["gains"] else 0.0,
        "ms_p50": ms[len(ms) // 2] if ms else 0.0,
        "ms_p95": ms[int(len(ms) * .95)] if ms else 0.0,
    }
    return r, regrets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--param", action="append", default=[])
    ap.add_argument("--powers", default=None,
                    help="扫描多个 WQ_FAN_POWER，如 1.0,0.7,0.5,0.35")
    ap.add_argument("--show-regrets", type=int, default=5)
    a = ap.parse_args()

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)
    cases = pool.get("ready") or []
    print("已听牌样本: %d" % len(cases))

    if a.powers:
        PARAM_KEY = "WQ_FAN_POWER"
        raw = a.powers
        if ":" in raw:
            PARAM_KEY, raw = raw.split(":", 1)
        powers = [float(x) for x in raw.split(",")]
        print("扫描参数: %s" % PARAM_KEY)
        print()
        print("%-8s %-12s %-8s %-8s %-10s %-10s %-8s"
              % ("fan_pow", "opportunity", "regret", "correct%", "regret%", "avg_gain", "ms_p95"))
        print("-" * 76)
        rows = []
        for p in powers:
            r, _ = evaluate(cases, {PARAM_KEY: p})
            rows.append((p, r))
            print("%-8.2f %-12d %-8d %-8.1f %-10.2f %-10.4f %-8.0f"
                  % (p, r["opportunity"], r["regret"], r["accuracy_pct"],
                     r["regret_pct"], r["avg_gain"], r["ms_p95"]))
        print()
        best = min(rows, key=lambda x: (x[1]["regret_pct"], -x[1]["accuracy_pct"]))
        print("最优: %s=%.2f  错误率 %.2f%%  正确率 %.1f%%"
              % (PARAM_KEY, best[0], best[1]["regret_pct"], best[1]["accuracy_pct"]))
        return 0

    params = {}
    for kv in a.param:
        if "=" in kv:
            k, v = kv.split("=", 1)
            params[k] = float(v)
    r, regrets = evaluate(cases, params, verbose=a.show_regrets > 0)

    print()
    print("=" * 74)
    print("评判结果")
    print("=" * 74)
    print("  样本 %d   异常 %d" % (r["n"], r["err"]))
    print("  已听牌候选可达 %d" % r["ready"])
    print("  有选择空间(最优比次优高15%%以上) %d" % r["opportunity"])
    print("  无选择空间 %d" % (r["n"] - r["opportunity"] - r["err"]))
    print()
    print("  ★ 选错次数 %d   错误率 %.2f%%" % (r["regret"], r["regret_pct"]))
    print("  ★ 选对次数 %d   正确率 %.1f%%" % (r["pick_optimal"], r["accuracy_pct"]))
    print("  平均 win_prob 差额 %+.4f (负数=有损失)" % r["avg_gain"])
    print("  耗时 p50 %.1f  p95 %.1f ms" % (r["ms_p50"], r["ms_p95"]))

    if regrets:
        print()
        print("选错的具体案例（前 %d 个）:" % min(a.show_regrets, len(regrets)))
        for g in regrets[:a.show_regrets]:
            print("  %s  选中 %-14s win=%.3f 活%d   |  最优 %-14s win=%.3f 活%d   损失 %.4f"
                  % (g["ts"], g["picked"], g["picked_wp"], g["pick_outs"],
                     g["best"], g["best_wp"], g["best_outs"], g["gain_if_better"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
# -*- coding: utf-8 -*-
"""
train_ev.py — 用「期望倍底分」训练的评估器

与 train_eval.py 的区别：
    train_eval.py 只看 win_prob（能不能胡）
    train_ev.py   看 win_prob × 倍底分（胡了值多少钱）  ← 这才是净收益

核心指标：
    ev_loss_total   所有局面「选中项 EV」与「最优项 EV」的差额总和（倍数）
    ev_loss_yuan    同上换算成元（1 倍底分 = 1 元）
    ev_optimal_pct  选中项就是 EV 最优的占比
    ev_gain_vs_old  相比旧算法（纯 win_prob）多赚的期望

用法：
    python train_ev.py pool_all.json
    python train_ev.py pool_all.json --powers "WQ_FAN_POWER:0.5,0.7,1.0"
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


def ev_of_candidate(c):
    """从 decision_candidate 字典算期望倍底分"""
    wp = c.get("win_prob")
    if wp is None or wp <= 0:
        return 0.0
    outs = c.get("live_outs") or 0
    wv = c.get("wait_value") or 0
    return EV.score_ready_candidate(wp, outs, wv)


def evaluate(cases, params=None, base_yuan=1.0, verbose=False):
    import decider
    if params:
        for k, v in params.items():
            if hasattr(decider, k):
                setattr(decider, k, v)

    st = {
        "n": 0, "err": 0, "ready": 0,
        "opportunity": 0,
        "optimal": 0,
        "ev_picked_total": 0.0,
        "ev_best_total": 0.0,
        "ev_loss": 0.0,
        "ev_gain_old": 0.0,
        "ms": [],
    }
    losses = []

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
        ready = [c for c in cands
                 if c.get("shanten") == 0 and c.get("win_prob") is not None]
        if not ready:
            continue
        st["ready"] += 1
        ready.sort(key=lambda x: -(x.get("score") or 0))
        pick = ready[0]

        evs = [(c, ev_of_candidate(c)) for c in ready]
        best_c, best_ev = max(evs, key=lambda x: x[1])
        pick_ev = ev_of_candidate(pick)

        # 只在有实质差异时计入（最优 EV 比次优高 10% 以上）
        ev_sorted = sorted((e for _, e in evs), reverse=True)
        if len(ev_sorted) < 2 or ev_sorted[0] <= ev_sorted[1] * 1.10:
            continue
        st["opportunity"] += 1
        st["ev_picked_total"] += pick_ev
        st["ev_best_total"] += best_ev

        if pick_ev >= best_ev * 0.95:
            st["optimal"] += 1
        else:
            loss = best_ev - pick_ev
            st["ev_loss"] += loss
            losses.append({
                "ts": item.get("ts"),
                "picked": pick.get("tile"),
                "picked_wp": pick.get("win_prob"),
                "picked_outs": pick.get("live_outs"),
                "picked_fan": (pick.get("wait_value") or 0) / max(1, pick.get("live_outs") or 1),
                "picked_ev": round(pick_ev, 4),
                "best": best_c.get("tile"),
                "best_wp": best_c.get("win_prob"),
                "best_outs": best_c.get("live_outs"),
                "best_fan": (best_c.get("wait_value") or 0) / max(1, best_c.get("live_outs") or 1),
                "best_ev": round(best_ev, 4),
                "loss": round(loss, 4),
            })

    ms = sorted(st["ms"])
    n_opp = st["opportunity"]
    return {
        "n": st["n"],
        "err": st["err"],
        "ready": st["ready"],
        "opportunity": n_opp,
        "optimal": st["optimal"],
        "optimal_pct": 100.0 * st["optimal"] / n_opp if n_opp else 0.0,
        "ev_picked_avg": st["ev_picked_total"] / n_opp if n_opp else 0.0,
        "ev_best_avg": st["ev_best_total"] / n_opp if n_opp else 0.0,
        "ev_loss_total": st["ev_loss"],
        "ev_loss_yuan": st["ev_loss"] * base_yuan,
        "ev_loss_per_case": st["ev_loss"] / n_opp if n_opp else 0.0,
        "ms_p50": ms[len(ms) // 2] if ms else 0.0,
        "ms_p95": ms[int(len(ms) * .95)] if ms else 0.0,
    }, losses


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--powers", default=None)
    ap.add_argument("--param", action="append", default=[])
    ap.add_argument("--base-yuan", type=float, default=1.0,
                    help="1 倍底分 = 多少元")
    ap.add_argument("--show-loss", type=int, default=8)
    ap.add_argument("--split", action="store_true")
    a = ap.parse_args()

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)
    cases = pool.get("ready") or []
    print("已听牌样本: %d  (1 倍底分 = %.2f 元)" % (len(cases), a.base_yuan))

    if a.split:
        train = [c for i, c in enumerate(cases) if i % 2 == 0]
        valid = [c for i, c in enumerate(cases) if i % 2 == 1]
    else:
        train = valid = None

    if a.powers:
        PARAM_KEY = "WQ_FAN_POWER"
        raw = a.powers
        if ":" in raw:
            PARAM_KEY, raw = raw.split(":", 1)
        vals = [float(x) for x in raw.split(",")]
        print()
        print("扫描参数: %s" % PARAM_KEY)
        print("%-8s %-8s %-10s %-12s %-14s %-10s"
              % ("值", "有空间", "EV最优%", "选中EV均值", "最优EV均值", "总损失(元)"))
        print("-" * 74)
        rows = []
        for v in vals:
            r, _ = evaluate(cases, {PARAM_KEY: v}, a.base_yuan)
            rows.append((v, r))
            print("%-8.2f %-8d %-10.1f %-12.4f %-14.4f %-10.2f"
                  % (v, r["opportunity"], r["optimal_pct"],
                     r["ev_picked_avg"], r["ev_best_avg"], r["ev_loss_yuan"]))
        print()
        best = max(rows, key=lambda x: x[1]["ev_picked_avg"])
        print("最优 %s=%.2f  选择EV均值 %.4f 倍底分（=%.2f 元/局）"
              % (PARAM_KEY, best[0], best[1]["ev_picked_avg"],
                 best[1]["ev_picked_avg"] * a.base_yuan))
        return 0

    params = {}
    for kv in a.param:
        if "=" in kv:
            k, v = kv.split("=", 1)
            params[k] = float(v)

    if a.split:
        r_tr, l_tr = evaluate(train, params, a.base_yuan)
        r_va, l_va = evaluate(valid, params, a.base_yuan)
        print()
        print("%-22s %-14s %-14s" % ("指标", "train", "valid"))
        print("-" * 54)
        for k in ("n", "ready", "opportunity", "optimal_pct",
                  "ev_picked_avg", "ev_best_avg", "ev_loss_yuan"):
            print("%-22s %-14s %-14s"
                  % (k, round(r_tr[k], 4) if isinstance(r_tr[k], float) else r_tr[k],
                     round(r_va[k], 4) if isinstance(r_va[k], float) else r_va[k]))
        return 0

    r, losses = evaluate(cases, params, a.base_yuan)
    print()
    print("=" * 74)
    print("期望倍底分评估")
    print("=" * 74)
    print("  样本 %d  异常 %d  已听牌 %d" % (r["n"], r["err"], r["ready"]))
    print("  有实质选择空间 %d" % r["opportunity"])
    print()
    print("  ★ EV 最优占比 %.1f%%" % r["optimal_pct"])
    print("  ★ 选中项 EV 均值 %.4f 倍底分 = %.2f 元" %
          (r["ev_picked_avg"], r["ev_picked_avg"] * a.base_yuan))
    print("  ★ 理论最优 EV 均值 %.4f 倍底分 = %.2f 元" %
          (r["ev_best_avg"], r["ev_best_avg"] * a.base_yuan))
    print("  总损失 %.4f 倍底分 = %.2f 元（%d 局，均 %.4f 元/局）"
          % (r["ev_loss_total"], r["ev_loss_yuan"],
             r["opportunity"], r["ev_loss_per_case"] * a.base_yuan))
    print("  耗时 p50 %.1f  p95 %.1f ms" % (r["ms_p50"], r["ms_p95"]))

    if losses:
        losses.sort(key=lambda x: -x["loss"])
        print()
        print("损失最大的 %d 个局面:" % min(a.show_loss, len(losses)))
        for g in losses[:a.show_loss]:
            print("  %s" % g["ts"])
            print("    选中 %-13s win=%.3f 活%d %.1f番 EV=%.4f"
                  % (g["picked"], g["picked_wp"], g["picked_outs"],
                     g["picked_fan"], g["picked_ev"]))
            print("    最优 %-13s win=%.3f 活%d %.1f番 EV=%.4f   损失 %.4f 倍 = %.2f 元"
                  % (g["best"], g["best_wp"], g["best_outs"],
                     g["best_fan"], g["best_ev"], g["loss"],
                     g["loss"] * a.base_yuan))
    return 0


if __name__ == "__main__":
    sys.exit(main())
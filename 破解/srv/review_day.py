# -*- coding: utf-8 -*-
"""
review_day.py — 深度复盘指定日期的决策日志

统计维度：
    1. 局面分布：向听分布、回合分布、剩余牌分布
    2. 上听/听牌质量：有多少次已听牌、首选听口活口数分布、win_prob 分布
    3. 疑似问题局面：
       - 快听但活口 <= 2（死听风险）
       - 已听牌但首选与次选 win_prob 差距极小（决策摇摆）
       - 高威胁时仍在进攻
    4. 退听记录：relaxed=True 的次数与原因
    5. 耗时：单次决策耗时分布

用法：
    python review_day.py 20261121
    python review_day.py 20261121 --top 20
"""
import argparse
import collections
import json
import os
import sys
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "decide_log")


def load(path):
    rows = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--dump", default=None, help="把可疑局面写到这个 jsonl")
    a = ap.parse_args()

    path = os.path.join(LOG_DIR, "decide_%s.jsonl" % a.day)
    if not os.path.isfile(path):
        print("找不到日志:", path)
        return 1

    rows = load(path)
    print("=" * 78)
    print("复盘 %s   共 %d 条决策" % (a.day, len(rows)))
    print("=" * 78)

    # ---- 基础分布 ----
    shanten_dist = collections.Counter()
    action_dist = collections.Counter()
    turn_dist = collections.Counter()
    remain_dist = collections.Counter()
    ready_rows = []
    problem_dead = []
    problem_close = []
    relax_rows = []
    err_rows = []
    hand_sizes = collections.Counter()

    for r in rows:
        resp = r.get("response") or {}
        an = resp.get("analysis") or {}
        body = r.get("body") or {}
        state = body.get("state") or {}
        act = resp.get("action_type")
        action_dist[act] += 1
        sh = an.get("shanten")
        if isinstance(sh, int):
            shanten_dist[sh] += 1
        rn = state.get("remaining_tiles")
        if isinstance(rn, int):
            remain_dist[(rn // 10) * 10] += 1
        hc = len(state.get("hand") or [])
        hand_sizes[hc] += 1

        wq = an.get("wait_quality")
        if wq and wq.get("error"):
            err_rows.append((r.get("ts"), wq.get("error"), wq.get("detail")))
        if wq and wq.get("relaxed"):
            relax_rows.append((r.get("ts"), wq))

        cands = an.get("decision_candidates") or []
        if not cands:
            continue
        cands = sorted(cands, key=lambda x: -(x.get("score") or 0))
        pick = cands[0]
        if pick.get("shanten") == 0:
            ready_rows.append((r.get("ts"), pick, cands))
            outs = pick.get("live_outs") or 0
            wp = pick.get("win_prob")
            if outs <= 2:
                problem_dead.append((r.get("ts"), pick, cands, state))
            # 首选与次选 win_prob 极接近
            if len(cands) >= 2:
                p2 = cands[1]
                w1, w2 = pick.get("win_prob"), p2.get("win_prob")
                if w1 and w2 and abs(w1 - w2) < 0.005 and pick.get("live_outs") == p2.get("live_outs"):
                    problem_close.append((r.get("ts"), cands))

    def pct(n):
        return "%.1f%%" % (100.0 * n / max(1, len(rows)))

    print()
    print("【1】动作分布")
    for k, v in action_dist.most_common():
        print("   %-12s %6d  %s" % (k, v, pct(v)))

    print()
    print("【2】向听分布（analysis.shanten）")
    for k in sorted(shanten_dist):
        print("   %2d 向听  %6d  %s" % (k, shanten_dist[k], pct(shanten_dist[k])))

    print()
    print("【3】手牌张数分布")
    for k in sorted(hand_sizes):
        print("   %2d 张  %6d  %s" % (k, hand_sizes[k], pct(hand_sizes[k])))

    print()
    print("【4】剩余牌分布")
    for k in sorted(remain_dist):
        print("   %3d+ 张  %6d  %s" % (k, remain_dist[k], pct(remain_dist[k])))

    durs = []
    for r in rows:
        try:
            durs.append(float(r.get("duration_ms") or 0))
        except (TypeError, ValueError):
            pass
    if durs:
        durs.sort()
        n = len(durs)
        print()
        print("【4.5】决策耗时（ms）")
        print("   中位 %.1f   p90 %.1f   p99 %.1f   最大 %.1f   均值 %.1f"
              % (durs[n // 2], durs[int(n * .9)], durs[int(n * .99)], durs[-1],
                 sum(durs) / n))
        slow = sum(1 for d in durs if d > 500)
        print("   >500ms 的决策：%d 次 (%.2f%%)" % (slow, 100.0 * slow / n))

    print()
    print("【5】已听牌决策：%d 次 (%.1f%%)" % (len(ready_rows), 100.0 * len(ready_rows) / max(1, len(rows))))
    if ready_rows:
        outs_hist = collections.Counter()
        wp_bins = collections.Counter()
        for ts, pick, cands in ready_rows:
            outs_hist[pick.get("live_outs") or 0] += 1
            wp = pick.get("win_prob")
            if wp is None:
                wp_bins["None"] += 1
            else:
                wp_bins["%.2f" % (round(wp * 20) / 20)] += 1
        print("   首选活口数分布：")
        for k in sorted(outs_hist):
            print("      %2d 张活口  %5d  %5.1f%%" % (k, outs_hist[k],
                                                     100.0 * outs_hist[k] / len(ready_rows)))
        print("   首选 win_prob 分布：")
        for k in sorted(wp_bins):
            print("      %-6s  %5d  %5.1f%%" % (k, wp_bins[k], 100.0 * wp_bins[k] / len(ready_rows)))

    print()
    print("【6】问题局面")
    print("   A. 已听但活口 <= 2 张（死听/绝张风险）：%d 次 (%.1f%%)"
          % (len(problem_dead), 100.0 * len(problem_dead) / max(1, len(rows))))
    for ts, pick, cands, state in problem_dead[:a.top]:
        alt = [c for c in cands[1:] if (c.get("win_prob") or 0) > 0]
        alt_s = ("次选 %s 活%d win=%.2f" % (alt[0]["tile"], alt[0]["live_outs"],
                                            alt[0]["win_prob"] or 0)) if alt else "无更优"
        print("      %s  打%-14s 活%-2d win=%-6s  %s"
              % (ts, pick["tile"], pick.get("live_outs") or 0,
                 pick.get("win_prob"), alt_s))

    print()
    print("   B. 首选与次选 win_prob 极接近且活口相同（摇摆）：%d 次" % len(problem_close))
    for ts, cands in problem_close[:min(a.top, 6)]:
        print("      %s  %s" % (ts, " vs ".join(
            "%s(%.3f)" % (c["tile"], c.get("win_prob") or 0) for c in cands[:3])))

    print()
    print("   C. 退听（relaxed=True）：%d 次" % len(relax_rows))
    for ts, wq in relax_rows[:a.top]:
        print("      %s  快听win=%.3f -> 慢听win=%.3f 打%s"
              % (ts, (wq.get("fast") or {}).get("win_prob") or 0,
                 (wq.get("slow") or {}).get("win_prob") or 0, wq.get("slow_tile")))

    print()
    print("   D. wait_quality 计算异常：%d 次" % len(err_rows))
    errc = collections.Counter(e[1] for e in err_rows)
    for k, v in errc.most_common():
        print("      %-24s %d" % (k, v))
    for e in err_rows[:5]:
        print("        例: %s %s %s" % e)

    if a.dump:
        with open(a.dump, "w", encoding="utf-8") as f:
            for ts, pick, cands, state in problem_dead:
                f.write(json.dumps({"ts": ts, "pick": pick, "cands": cands,
                                    "state": {k: state.get(k) for k in
                                              ("hand", "melds", "my_index", "dingque_suit",
                                               "remaining_tiles", "river", "discards")}},
                                   ensure_ascii=False) + "\n")
        print("\n可疑局面已写到", a.dump)

    return 0


if __name__ == "__main__":
    sys.exit(main())
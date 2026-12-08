# -*- coding: utf-8 -*-
"""
replay_bench.py — 用真实历史局面重跑当前决策，对比新旧行为

用途：
    1. 把日志里的局面原样灌回 decider.decide_state
    2. 记录新决策与旧决策是否不同
    3. 对已听牌局面统计：活口数、win_prob 有没有变好
    4. 输出可疑局面（新决策活口更少 = 回退）供人工核查

用法：
    python replay_bench.py 20261121
    python replay_bench.py 20261121 --limit 500 --only-ready
"""
import argparse
import collections
import json
import os
import sys
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import decider

LOG_DIR = os.path.join(HERE, "decide_log")


def load(day):
    path = os.path.join(LOG_DIR, "decide_%s.jsonl" % day)
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def label(x):
    if not x:
        return "?"
    if isinstance(x, dict):
        return "%s%s" % (["万", "筒", "条"][x.get("suit", 0)], x.get("rank", "?"))
    return str(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only-ready", action="store_true")
    ap.add_argument("--dump", default=None)
    a = ap.parse_args()

    rows = load(a.day)
    if not rows:
        print("无日志")
        return 1
    print("载入 %d 条决策" % len(rows))

    stats = collections.Counter()
    changes = []
    worse = []
    ready_cmp = []
    durs = []
    n_done = 0

    for r in rows:
        body = r.get("body") or {}
        old = r.get("response") or {}
        old_an = old.get("analysis") or {}
        old_cands = old_an.get("decision_candidates") or []
        if a.only_ready:
            if old_an.get("shanten") != 0:
                continue
        if not body.get("state"):
            continue
        if a.limit and n_done >= a.limit:
            break

        t0 = perf_counter()
        try:
            new = decider.decide_state(body)
        except Exception as e:
            stats["err_" + type(e).__name__] += 1
            continue
        dt = (perf_counter() - t0) * 1000
        durs.append(dt)
        n_done += 1
        stats["total"] += 1

        new_an = new.get("analysis") or {}
        new_cands = new_an.get("decision_candidates") or []
        old_act = old.get("action_type")
        new_act = new.get("action_type")
        old_tile = old.get("tile_label")
        new_tile = new.get("tile_label")

        if old_act != new_act:
            stats["action_changed"] += 1
        if old_act == "discard" and new_act == "discard" and old_tile != new_tile:
            stats["tile_changed"] += 1
            # 比较活口
            def pick_of(cands, tile_label):
                for c in cands:
                    if c.get("tile") == tile_label:
                        return c
                return None
            o = pick_of(old_cands, old_tile)
            nw = pick_of(new_cands, new_tile)
            if o and nw:
                oo = o.get("live_outs") or 0
                no = nw.get("live_outs") or 0
                if no < oo:
                    stats["outs_worse"] += 1
                    worse.append((r.get("ts"), old_tile, oo, new_tile, no, o, nw))
                elif no > oo:
                    stats["outs_better"] += 1
                if oo <= 2 and no > oo:
                    stats["dead_to_alive"] += 1
                    changes.append((r.get("ts"), old_tile, oo, new_tile, no))

        if old_an.get("shanten") == 0 and new_an.get("shanten") == 0:
            op = old_cands[0] if old_cands else None
            np_ = new_cands[0] if new_cands else None
            if op and np_:
                ready_cmp.append((op.get("live_outs") or 0, np_.get("live_outs") or 0))

    print()
    print("=" * 78)
    print("重跑完成 %d 条" % n_done)
    print("=" * 78)
    for k, v in sorted(stats.items()):
        print("  %-20s %d" % (k, v))

    if durs:
        durs.sort()
        n = len(durs)
        print()
        print("  耗时 中位 %.1f  p90 %.1f  p99 %.1f  最大 %.1f (ms)"
              % (durs[n // 2], durs[int(n * .9)], durs[int(n * .99)], durs[-1]))

    if ready_cmp:
        ob = sum(x for x, y in ready_cmp) / len(ready_cmp)
        nb = sum(y for x, y in ready_cmp) / len(ready_cmp)
        print()
        print("  已听牌局面 平均活口：旧 %.2f  ->  新 %.2f  (%+.2f)"
              % (ob, nb, nb - ob))
        dead_old = sum(1 for x, y in ready_cmp if x <= 2)
        dead_new = sum(1 for x, y in ready_cmp if y <= 2)
        print("  活口 <=2 的局面：旧 %d (%.1f%%)  ->  新 %d (%.1f%%)"
              % (dead_old, 100.0 * dead_old / len(ready_cmp),
                 dead_new, 100.0 * dead_new / len(ready_cmp)))

    if changes:
        print()
        print("  死听 -> 变活（改善）：%d 次" % len(changes))
        for ts, ot, oo, nt, no in changes[:15]:
            print("     %s  旧打%s(活%d) -> 新打%s(活%d)" % (ts, ot, oo, nt, no))

    if worse:
        print()
        print("  !! 活口变差（需核查）：%d 次" % len(worse))
        for ts, ot, oo, nt, no, o, nw in worse[:15]:
            print("     %s  旧打%s(活%d win=%s) -> 新打%s(活%d win=%s)"
                  % (ts, ot, oo, o.get("win_prob"), nt, no, nw.get("win_prob")))

    if a.dump and worse:
        with open(a.dump, "w", encoding="utf-8") as f:
            for item in worse:
                f.write(json.dumps({"ts": item[0], "old": item[5], "new": item[6]},
                                   ensure_ascii=False) + "\n")
        print("\n回退局面已写到", a.dump)

    return 0


if __name__ == "__main__":
    sys.exit(main())
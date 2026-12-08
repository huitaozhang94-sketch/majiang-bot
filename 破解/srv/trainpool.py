# -*- coding: utf-8 -*-
"""
trainpool.py — 从真实日志提取「有价值的训练局面池」

为什么要池：随机发 14 张手牌，上听概率 < 1%，模拟器测不到关键行为。
真实日志里已经有 700+ 个已听牌局面、700+ 个一向听局面，直接拿来用。

池子结构：
    ready   已听牌（0 向听）局面
    near    一向听局面
    other   其余

用法：
    python trainpool.py 20261121 --out pool_20261121.json
    python trainpool.py 20261121 20261122 --out pool_multi.json
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "decide_log")


def collect(days):
    pool = {"ready": [], "near": [], "other": []}
    seen = set()
    for day in days:
        path = os.path.join(LOG_DIR, "decide_%s.jsonl" % day)
        if not os.path.isfile(path):
            print("跳过（不存在）:", path)
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                resp = d.get("response") or {}
                an = resp.get("analysis") or {}
                st = (d.get("body") or {}).get("state") or {}
                hand = st.get("hand") or []
                if not hand:
                    continue
                key = (tuple((t.get("suit"), t.get("rank")) for t in hand),
                       st.get("dingque_suit"),
                       len(st.get("melds") or []),
                       st.get("remaining_tiles"))
                if key in seen:
                    continue
                seen.add(key)
                sh = an.get("shanten")
                item = {
                    "day": day,
                    "ts": d.get("ts"),
                    "shanten": sh,
                    "body": d.get("body"),
                    "old_response": d.get("response"),
                    "old_duration_ms": d.get("duration_ms"),
                }
                if sh == 0:
                    pool["ready"].append(item)
                elif sh == 1:
                    pool["near"].append(item)
                else:
                    pool["other"].append(item)
    return pool


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    pool = collect(a.days)
    total = sum(len(v) for v in pool.values())
    print("=" * 70)
    print("训练池汇总")
    print("=" * 70)
    for k, v in pool.items():
        print("  %-8s %d" % (k, len(v)))
    print("  %-8s %d" % ("合计", total))

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(pool, f, ensure_ascii=False)
    size = os.path.getsize(a.out) / 1024 / 1024
    print("\n已写到 %s  (%.1f MB)" % (a.out, size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
# -*- coding: utf-8 -*-
"""
trainsim.py — 模拟训练器：随机牌局批量跑决策，统计听牌质量指标

它跑的是「同一副 14 张手牌 + 随机牌河」下的决策，不看对手行为，
所以只能证明「同一局面下选出来的听口质量」，不能证明真实胜率。

核心指标（每次训练输出，用于横向比较不同参数）：
    ready_dead_pct   已听牌但活口<=2 的占比（越低越好）
    ready_avg_outs   已听牌平均活口数（越高越好）
    ready_avg_wp     已听牌平均 win_prob（越高越好）
    relax_count      退听次数
    err_count        异常次数
    ms_p50/ms_p95    耗时

用法：
    python trainsim.py --games 500
    python trainsim.py --games 2000 --seed 42 --param WQ_FAN_POWER=0.3
    python trainsim.py --games 500 --save baseline.json
"""
import argparse
import json
import os
import random
import statistics
import sys
from time import perf_counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

TILE_NAME = ("万", "筒", "条")


def tile(c):
    return {"suit": c // 9, "rank": c % 9 + 1}


def label(c):
    return "%s%d" % (TILE_NAME[c // 9], c % 9 + 1)


def make_wall(rng, exclude=()):
    """27 种牌，每种 4 张，扣掉 exclude 里的张数"""
    wall = []
    for c in range(27):
        wall.extend([c] * 4)
    for c in exclude:
        if c in wall:
            wall.remove(c)
    rng.shuffle(wall)
    return wall


def make_state(rng, hand13, visible_codes, dingque, remain):
    """拼一个最小可用的 state"""
    return {
        "hand": [tile(c) for c in hand13],
        "melds": [],
        "my_index": 0,
        "dingque_suit": dingque,
        "remaining_tiles": remain,
        "room_options": {},
        "won_players": [],
        "is_my_turn": True,
        "has_drawn": True,
        "discards": {"1": [], "2": [], "3": []},
        "river": [tile(c) for c in visible_codes],
        "turn_counts": {"0": 1, "1": 1, "2": 1, "3": 1},
    }


def draw_hand14(rng):
    """抽一手合法的 14 张（每种最多 4 张），且不集中在单门太过"""
    while True:
        h = sorted(rng.choices(range(27), k=14))
        if max(h.count(c) for c in set(h)) > 4:
            continue
        return h


def run_games(games, seed, verbose_every=0):
    import decider
    import mj_engine as E
    import decision_value as V

    rng = random.Random(seed)
    stats = {
        "games": 0, "err": 0,
        "ready": 0, "ready_dead": 0, "ready_outs": [], "ready_wp": [],
        "relax": 0, "handled": 0,
        "ms": [],
    }
    errs = {}

    for gi in range(games):
        h14 = draw_hand14(rng)
        # 定缺：选手牌里最少的门
        suit_count = [sum(1 for c in h14 if c // 9 == s) for s in range(3)]
        dingque = suit_count.index(min(suit_count))
        # 如果最少门是 0 张，定缺那门没有牌可打，改用最少且非零
        if suit_count[dingque] == 0:
            nz = [s for s in range(3) if suit_count[s] > 0]
            if nz:
                dingque = min(nz, key=lambda s: suit_count[s])

        remain = rng.choice([60, 50, 40, 30, 24, 18, 12])
        # 随机牌河：从墙里抽 8~20 张作为已见牌
        n_vis = rng.randint(8, 20)
        wall = make_wall(rng, exclude=h14)
        vis_codes = wall[:n_vis]

        state = make_state(rng, h14, vis_codes, dingque, remain)
        body = {"state": state, "available": ["discard"]}

        t0 = perf_counter()
        try:
            resp = decider.decide_state(body)
        except Exception as e:
            stats["err"] += 1
            errs[type(e).__name__] = errs.get(type(e).__name__, 0) + 1
            continue
        dt = (perf_counter() - t0) * 1000
        stats["ms"].append(dt)
        stats["games"] += 1

        an = resp.get("analysis") or {}
        wq = an.get("wait_quality") or {}
        if wq.get("relaxed"):
            stats["relax"] += 1
        cands = sorted(an.get("decision_candidates") or [],
                       key=lambda x: -(x.get("score") or 0))
        if not cands:
            continue
        pick = cands[0]
        if pick.get("shanten") == 0 and resp.get("action_type") == "discard":
            stats["ready"] += 1
            outs = pick.get("live_outs") or 0
            stats["ready_outs"].append(outs)
            if outs <= 2:
                stats["ready_dead"] += 1
            wp = pick.get("win_prob")
            if wp is not None:
                stats["ready_wp"].append(wp)

        if verbose_every and (gi + 1) % verbose_every == 0:
            print("  [%d/%d] ready=%d dead=%d relax=%d err=%d"
                  % (gi + 1, games, stats["ready"], stats["ready_dead"],
                     stats["relax"], stats["err"]))

    ms = sorted(stats["ms"])
    out = {
        "games": stats["games"],
        "err": stats["err"],
        "err_kinds": errs,
        "ready": stats["ready"],
        "ready_dead": stats["ready_dead"],
        "ready_dead_pct": (100.0 * stats["ready_dead"] / stats["ready"]
                           if stats["ready"] else 0.0),
        "ready_avg_outs": (statistics.mean(stats["ready_outs"])
                           if stats["ready_outs"] else 0.0),
        "ready_avg_wp": (statistics.mean(stats["ready_wp"])
                         if stats["ready_wp"] else 0.0),
        "relax": stats["relax"],
        "ms_p50": ms[len(ms) // 2] if ms else 0.0,
        "ms_p95": ms[int(len(ms) * .95)] if ms else 0.0,
        "ms_max": ms[-1] if ms else 0.0,
    }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=500)
    ap.add_argument("--seed", type=int, default=20261121)
    ap.add_argument("--param", action="append", default=[],
                    help="覆盖模块级参数，如 WQ_FAN_POWER=0.3")
    ap.add_argument("--save", default=None)
    a = ap.parse_args()

    import decider
    applied = {}
    for kv in a.param:
        if "=" not in kv:
            continue
        k, v = kv.split("=", 1)
        if hasattr(decider, k):
            old = getattr(decider, k)
            new = type(old)(v) if not isinstance(old, bool) else (v.lower() in ("1", "true"))
            setattr(decider, k, new)
            applied[k] = (old, new)
            print("参数覆盖: %s %r -> %r" % (k, old, new))

    print("=" * 74)
    print("模拟训练：%d 局  seed=%d" % (a.games, a.seed))
    print("=" * 74)

    t0 = perf_counter()
    r = run_games(a.games, a.seed, verbose_every=max(100, a.games // 5))
    total = perf_counter() - t0

    print()
    print("结果：")
    print("  完成局数           %d" % r["games"])
    print("  异常               %d  %s" % (r["err"], r["err_kinds"] or ""))
    print("  已听牌决策         %d" % r["ready"])
    print("  其中活口<=2        %d  (%.2f%%)" % (r["ready_dead"], r["ready_dead_pct"]))
    print("  已听牌平均活口     %.2f" % r["ready_avg_outs"])
    print("  已听牌平均 win_prob %.4f" % r["ready_avg_wp"])
    print("  退听次数           %d" % r["relax"])
    print("  耗时 ms            p50 %.1f  p95 %.1f  max %.1f"
          % (r["ms_p50"], r["ms_p95"], r["ms_max"]))
    print("  总耗时             %.1fs  (%.1f 局/秒)" % (total, r["games"] / max(total, .001)))

    if a.save:
        with open(a.save, "w", encoding="utf-8") as f:
            json.dump({"params": {k: list(v) for k, v in applied.items()}, "result": r},
                      f, ensure_ascii=False, indent=2)
        print("\n已保存到", a.save)

    return 0


if __name__ == "__main__":
    sys.exit(main())
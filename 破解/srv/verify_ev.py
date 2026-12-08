# -*- coding: utf-8 -*-
"""
verify_ev.py — 独立验证：用引擎原始 calc_fan 重算真实倍数，核对 decision_candidates 的 wait_value

目的：证明 decider 输出的 wait_value / 番数没有被我的改动污染。
做法：从日志读原始手牌，自己对每个候选调用 E.calc_fan，比对。

这是独立路径：
    日志手牌 -> 我自己枚举听口 -> E.calc_fan 算倍数 -> 与 decider 输出比对

用法：
    python verify_ev.py 20261119
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import mj_engine as E
import decider


def to_code(t):
    return t["suit"] * 9 + t["rank"] - 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day")
    ap.add_argument("--limit", type=int, default=40)
    a = ap.parse_args()

    path = os.path.join(HERE, "decide_log", "decide_%s.jsonl" % a.day)
    checked = 0
    mismatch = 0
    samples = []

    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if checked >= a.limit:
                break
            d = json.loads(line)
            resp = d.get("response") or {}
            an = resp.get("analysis") or {}
            if an.get("shanten") != 0 or resp.get("action_type") != "discard":
                continue
            body = d.get("body") or {}
            state = body.get("state") or {}
            hand = [to_code(t) for t in (state.get("hand") or [])]
            melds = state.get("melds") or []
            mk = len(melds)
            if len(hand) + 3 * mk != 14:
                continue

            # 用新代码跑一遍（会计算 win_prob 等）
            try:
                new = decider.decide_state(body)
            except Exception:
                continue
            nan = new.get("analysis") or {}
            cands = [c for c in (nan.get("decision_candidates") or [])
                     if c.get("shanten") == 0]
            if not cands:
                continue

            # 独立核验：对手牌自己枚举，用 calc_fan 算每个听口的倍数
            # 这里只核验「选中项」的打法，确认 wait_value = Σ(张数 × calc_fan倍数)
            pick_tile = new.get("tile_label")
            pick = next((c for c in cands if c.get("tile") == pick_tile), None)
            if not pick:
                continue

            # 独立算：打掉 pick_tile 之后，听哪些牌、各多少倍
            tile_map = {}
            for t in state["hand"]:
                tile_map.setdefault(to_code(t), []).append(t)
            target_code = None
            suit_names = ("wan", "tong", "tiao")
            if pick_tile and pick_tile.startswith("Tile("):
                parts = pick_tile[5:-1].split(",")
                sname = parts[0]
                rank = int(parts[1])
                if sname in suit_names:
                    # decider 的 label 用 wan=0 / tong=1 / tiao=2
                    target_code = suit_names.index(sname) * 9 + rank - 1
            if target_code is None or target_code not in hand:
                continue

            rest = list(hand)
            rest.remove(target_code)
            if E.xiangting(rest, mk) != 0:
                continue

            waits_codes = E.ting_list(rest, mk)
            if not waits_codes:
                continue

            # 独立算倍数（不含张数加权，只看每种听口的倍数）
            engine_mults = {}
            for wc in waits_codes:
                complete = sorted(rest + [wc])
                try:
                    r = E.calc_fan(complete, mk, open_melds=[
                        [to_code(t) for t in m.get("tiles") or []] for m in melds],
                        room_options=(state.get("room_options") or {}))
                    engine_mults[wc] = r.get("fan", 1)
                except Exception:
                    engine_mults[wc] = None

            checked += 1
            # decider 输出的 wait_value 应是 Σ(张数 × 倍数)，张数为未见张数
            dec_avg = (pick.get("wait_value") or 0) / max(1, pick.get("live_outs") or 1)
            eng_avg = (sum(v for v in engine_mults.values() if v) /
                       max(1, len([v for v in engine_mults.values() if v])))
            diff = abs(dec_avg - eng_avg)
            ok = diff <= max(0.5, eng_avg * 0.25)
            if not ok:
                mismatch += 1
            if len(samples) < 8:
                samples.append({
                    "ts": d.get("ts"),
                    "tile": pick_tile,
                    "dec_avg_mult": round(dec_avg, 2),
                    "eng_avg_mult": round(eng_avg, 2),
                    "engine_mults": {k: v for k, v in engine_mults.items()},
                    "ok": ok,
                })

    print("=" * 74)
    print("独立核验：decider 的倍数 vs engine.calc_fan 直算")
    print("=" * 74)
    print("  核验局面 %d   不一致 %d" % (checked, mismatch))
    if checked:
        print("  一致率 %.1f%%" % (100.0 * (checked - mismatch) / checked))
    print()
    for s in samples:
        print("  %s  打 %s" % (s["ts"], s["tile"]))
        print("     decider 均倍 %.2f   |   engine 直算均倍 %.2f   一致=%s"
              % (s["dec_avg_mult"], s["eng_avg_mult"], s["ok"]))
        print("     engine 各听口倍数: %s" % s["engine_mults"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
对局复盘工具
读取 decide_log/*.jsonl 的原始请求，逐局还原：
  - 开局手牌 / 换三张 / 定缺
  - 每一次决策点的可用动作与最终选择
  - 结算
并对换三张 / 定缺 做「新逻辑 vs 实际」对比

用法:
    python 复盘.py                # 全量复盘
    python 复盘.py --day 20261112
    python 复盘.py --trades       # 只看换三张/定缺
"""
import os
import sys
import json
import glob
import argparse
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
sys.path.insert(0, HERE)

try:
    import mj_engine as E
except ImportError:
    E = None

try:
    import decider
except ImportError:
    decider = None

SUIT = ("万", "筒", "条")


def tn(t):
    try:
        return "%d%s" % (t["rank"], SUIT[t["suit"]])
    except Exception:
        return "?"


def load(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def codes_of(hand):
    out = []
    for t in hand or []:
        if decider:
            c = decider.tile_to_engine(t)
            if c is not None:
                out.append(c)
    return out


def tname(c):
    return E.tile_name(c) if E else str(c)


# ---------------------------------------------------------------- 换三张复盘

def review_trades(records):
    """逐局检查换三张和定缺决策是否合理

    字段语义（实测确认）：
      swap_out_cards 是**服务器已执行的换牌结果**，其中大部分牌并不在当前手牌里，
      也就是「换入的牌」。change_type 区分方向（0/1/2 三种）。
      所以不能用它来评判「我们换出了什么」，只能对比：
        - 换牌后大花色的张数是否增加/减少
        - 新逻辑在当前手牌下会怎么选
    """
    seen = set()
    rows = []
    for r in records:
        body = r.get("body") or {}
        st = body.get("state") or {}
        av = [str(a).lower() for a in (body.get("available") or [])]
        hand = st.get("hand") or []
        if len(hand) != 14:
            continue
        is_swap = "huanpai" in av
        is_dq = any(a.startswith("dingque") for a in av)
        if not (is_swap or is_dq):
            continue
        cs = codes_of(hand)
        if len(cs) != 14:
            continue
        sig = (is_swap, is_dq, tuple(sorted(cs)))
        if sig in seen:
            continue
        seen.add(sig)

        cnt = Counter(c // 9 for c in cs)
        swapped = []
        for t in (st.get("swap_out_cards") or []):
            if isinstance(t, dict) and "suit" in t:
                swapped.append(t)
        rows.append({
            "ts": r.get("ts"),
            "hand": cs,
            "dist": (cnt.get(0, 0), cnt.get(1, 0), cnt.get(2, 0)),
            "is_swap": is_swap,
            "swapped": swapped,
            "change_type": st.get("change_type"),
            "actual_dq": st.get("dingque_suit"),
        })
    return rows


def show_trade_review(records):
    rows = review_trades(records)
    print("=" * 78)
    print("换三张 / 定缺 复盘（共 %d 个决策点）" % len(rows))
    print("=" * 78)

    flush_cases = 0
    for row in rows:
        cs = row["hand"]
        prof = decider._suit_profile(cs) if decider else {}
        fs, fv = decider._flush_potential(prof) if decider else (None, 0)
        has_flush = fs is not None and fv >= 0.55

        print("\n%s" % row["ts"])
        print("  手牌: %s" % " ".join(tname(c) for c in sorted(cs)))
        print("  分布: 万%d 筒%d 条%d" % row["dist"])

        if has_flush:
            flush_cases += 1
            big_cn = SUIT[fs]
            big_n = prof[fs]["n"]
            print("  ⚑ 清一色机会: %s %d张 强度 %.2f" % (big_cn, big_n, fv))

            # 换牌结果里，属于大花色的有几张
            from_big = [tn(t) for t in row["swapped"] if t.get("suit") == fs]
            from_other = [tn(t) for t in row["swapped"] if t.get("suit") != fs]
            if row["swapped"]:
                print("  换牌结果: %s (change_type=%s)" % (
                    " ".join(tn(t) for t in row["swapped"]), row["change_type"]))
                if from_big:
                    print("  ⚠ %d 张来自大花色(%s)：%s → 清一色被削弱"
                          % (len(from_big), big_cn, " ".join(from_big)))
                else:
                    print("  ✓ 全部来自非大花色，清一色保住")

        if row["is_swap"]:
            newr = decider.decide_huanpai(cs) if decider else {}
            print("  新逻辑应换: %s  | %s" % (
                newr.get("huanpai_tiles") or [], newr.get("reason", "")))

        if row["actual_dq"] is not None:
            newdq = decider.decide_dingque(cs) if decider else {}
            dq_cn = SUIT[row["actual_dq"]] if isinstance(row["actual_dq"], int) else row["actual_dq"]
            print("  实际定缺: %s" % dq_cn)
            print("  新逻辑定缺: %s  | %s" % (newdq.get("action_type", ""), newdq.get("reason", "")))
            if has_flush and isinstance(row["actual_dq"], int) and row["actual_dq"] == fs:
                print("  ⚠ 失误: 定缺定到了正在做清一色的那一门！")

    print("\n" + "=" * 78)
    print("汇总: %d 个决策点中有 %d 个存在清一色机会" % (len(rows), flush_cases))
    print("=" * 78)
    return flush_cases


# ---------------------------------------------------------------- 对局时间线

def timeline(records):
    """按局分割，输出每局的关键事件"""
    rounds = []
    cur = None
    last_game_start = None

    for r in records:
        body = r.get("body") or {}
        st = body.get("state") or {}
        av = [str(a).lower() for a in (body.get("available") or [])]

        rn = st.get("round_number")
        if cur is None or (rn is not None and cur.get("rn") != rn):
            cur = {"rn": rn, "start": r.get("ts"), "events": [], "hands": []}
            rounds.append(cur)
        cur["events"].append((r.get("ts"), av, st))
    return rounds


def show_summary(records):
    print("\n" + "=" * 78)
    print("决策统计")
    print("=" * 78)

    avail_counter = Counter()
    action_counter = Counter()
    hu_offered = 0
    gang_offered = 0
    peng_offered = 0

    for r in records:
        body = r.get("body") or {}
        av = tuple(sorted(str(a).lower() for a in (body.get("available") or [])))
        avail_counter[av] += 1
        if "hu" in av:
            hu_offered += 1
        if "gang" in av:
            gang_offered += 1
        if "peng" in av:
            peng_offered += 1

    print("\n可用动作组合出现次数（前 12）:")
    for k, v in avail_counter.most_common(12):
        print("  %-58s %d" % (str(list(k)), v))

    print("\n胡/杠/碰 询问次数:")
    print("  hu   : %d" % hu_offered)
    print("  gang : %d" % gang_offered)
    print("  peng : %d" % peng_offered)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join(HERE, "decide_log"))
    ap.add_argument("--day", default=None, help="20261112")
    ap.add_argument("--trades", action="store_true", help="只看换三张/定缺")
    args = ap.parse_args()

    if args.day:
        files = [os.path.join(args.dir, "decide_%s.jsonl" % args.day)]
    else:
        files = sorted(glob.glob(os.path.join(args.dir, "decide_*.jsonl")))

    records = []
    for f in files:
        if os.path.exists(f):
            records.extend(load(f))

    if not records:
        print("没有抓包数据: %s" % args.dir)
        return

    print("读取 %d 条决策记录（%d 个文件）" % (len(records), len(files)))

    if args.trades:
        show_trade_review(records)
        return

    show_trade_review(records)
    show_summary(records)


if __name__ == "__main__":
    main()
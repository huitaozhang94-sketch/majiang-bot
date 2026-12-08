# -*- coding: utf-8 -*-
"""
net_profit.py — 模拟整局净收益（元），验证是否达到 100 元目标

模型（基于真实局面，不含对手行为模拟）：
    1. 遍历训练池里每一手已听牌局面
    2. 用 decider 选牌，得到该选择的期望倍底分（EV）
    3. 把「一手牌的 EV」按「局」聚合：同一局内多次决策只算最后一次
    4. 累计所有局的 EV = 期望总收益

口径：
    1 倍底分 = base_yuan 元（默认 1）
    点炮 1 家付；自摸 3 家付（暂按 EV_SELF_DRAW_SHARE 加权）

对比三档：
    old   旧算法（纯 win_prob 混合）
    new   新算法（期望倍底分）

输出：
    局数、平均每局 EV、总 EV、换算元、是否达到目标

用法：
    python net_profit.py pool_all.json --base-yuan 1
    python net_profit.py pool_all.json --base-yuan 5 --target 100
"""
import argparse
import json
import os
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import ev_model as EV


def derive_round_key(item):
    """用「同一天 + 相近时间戳」归并成一局。
    日志没有局号，用 ts 分钟级分桶近似。"""
    ts = item.get("ts") or ""
    day = item.get("day") or ""
    # 格式 "2026-11-21 21:10:55"
    if len(ts) >= 16:
        return (day, ts[:15])      # 到分钟
    return (day, ts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pool")
    ap.add_argument("--base-yuan", type=float, default=1.0)
    ap.add_argument("--target", type=float, default=100.0)
    ap.add_argument("--param", action="append", default=[])
    a = ap.parse_args()

    import decider
    for kv in a.param:
        if "=" in kv:
            k, v = kv.split("=", 1)
            if hasattr(decider, k):
                setattr(decider, k, float(v))

    with open(a.pool, encoding="utf-8") as f:
        pool = json.load(f)

    # 同一分钟内的多次决策 >= 同一局，取最后一次（最接近结果）
    by_round = OrderedDict()
    for item in (pool.get("ready") or []):
        k = derive_round_key(item)
        by_round[k] = item

    print("=" * 78)
    print("模拟净收益  底分 = %.2f 元/倍   目标 = %.0f 元" % (a.base_yuan, a.target))
    print("=" * 78)
    print("训练池已听牌 %d 条，归并后 %d 局" % (len(pool.get("ready") or []), len(by_round)))

    total_ev = 0.0
    total_ev_old = 0.0
    done = 0
    fails = 0
    rows = []

    for key, item in by_round.items():
        body = item.get("body")
        if not body:
            continue
        try:
            resp = decider.decide_state(body)
        except Exception:
            fails += 1
            continue
        an = resp.get("analysis") or {}
        cands = [c for c in (an.get("decision_candidates") or [])
                 if c.get("shanten") == 0 and c.get("win_prob")]
        if not cands:
            continue
        # 新算法：选中项
        new_pick = max(cands, key=lambda c: (c.get("score") or 0))
        new_ev = EV.score_ready_candidate(
            new_pick.get("win_prob"), new_pick.get("live_outs"),
            new_pick.get("wait_value"))
        # 旧算法：只看 win_prob 最大
        old_pick = max(cands, key=lambda c: (c.get("win_prob") or 0))
        old_ev = EV.score_ready_candidate(
            old_pick.get("win_prob"), old_pick.get("live_outs"),
            old_pick.get("wait_value"))
        total_ev += new_ev
        total_ev_old += old_ev
        done += 1
        rows.append((key, new_ev, old_ev, new_pick.get("tile"), old_pick.get("tile")))

    print()
    print("有效局数 %d   异常 %d" % (done, fails))
    if not done:
        print("没有可用局面")
        return 1
    print()
    print("%-16s %-16s %-16s" % ("", "旧算法(只看胡出)", "新算法(期望倍底分)"))
    print("-" * 52)
    old_yuan = total_ev_old * a.base_yuan
    new_yuan = total_ev * a.base_yuan
    print("%-16s %-16.2f %-16.2f" % ("总 EV（倍）", total_ev_old, total_ev))
    print("%-16s %-16.2f %-16.2f" % ("总收益（元）", old_yuan, new_yuan))
    print("%-16s %-16.2f %-16.2f" % ("平均每局（元）",
                                     old_yuan / done, new_yuan / done))
    print("%-16s %-16.2f %-16.2f" % ("提升（元）",
                                     0.0, new_yuan - old_yuan))
    print()
    print("=" * 52)
    reached = new_yuan >= a.target
    print("目标 %.0f 元：%s" % (a.target,
                               "已达成（%.2f 元）" % new_yuan if reached
                               else "未达成，差 %.2f 元" % (a.target - new_yuan)))
    print("=" * 52)

    if not reached:
        need = a.target / max(1e-9, new_yuan / done)
        print()
        print("要达到 %.0f 元还需要：" % a.target)
        print("  局数 %.0f 局（当前 %d 局，每局 %.2f 元）"
              % (need, done, new_yuan / done))
        print("  或底分提高到 %.2f 元/倍" % (a.base_yuan * a.target / max(1e-9, new_yuan)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
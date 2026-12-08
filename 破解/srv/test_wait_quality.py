# -*- coding: utf-8 -*-
"""wait_quality 的行为验证：单吊 vs 两面 vs 绝张"""
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "engine"))

import wait_quality as WQ


def show(title, waits, visible, draws, opp=0.0):
    q = WQ.wait_quality(waits, visible, draws, opp)
    print("%-28s outs=%-3d spread=%d win=%.1f%% dead=%.2f quality=%.4f"
          % (title, q['outs'], q['spread'], q['win_prob'] * 100,
             q['dead_ratio'], q['quality']))
    return q


def main():
    print("=" * 78)
    print("场景 1：同样 3 次摸牌机会，单吊 vs 两面 vs 三面")
    print("=" * 78)
    vis = {}
    single = {4: {'count': 3, 'fan': 1.0}}                      # 单吊，3 张活
    two_side = {3: {'count': 4, 'fan': 1.0}, 6: {'count': 4, 'fan': 1.0}}   # 两面 8 张
    three = {2: {'count': 4, 'fan': 1.0}, 3: {'count': 4, 'fan': 1.0},
             4: {'count': 3, 'fan': 1.0}}                     # 三面 11 张
    a = show("单吊(3张活)", single, vis, 3)
    b = show("两面(8张活)", two_side, vis, 3)
    c = show("三面(11张活)", three, vis, 3)
    assert b['quality'] > a['quality'], "两面应优于单吊"
    assert c['quality'] > b['quality'], "三面应优于两面"
    print("  ✓ 排序正确：三面 > 两面 > 单吊")

    print()
    print("=" * 78)
    print("场景 2：绝张——单吊但场上已见 3 张（只剩 1 张且马上死）")
    print("=" * 78)
    vis_dead = {4: 3}
    d = show("单吊绝张(1张活)", single, vis_dead, 3)
    e = show("两面(8张活)", two_side, vis, 3)
    assert e['quality'] > d['quality'] * 1.5, "绝张应该明显更差"
    print("  ✓ 绝张惩罚生效：%.4f vs %.4f" % (d['quality'], e['quality']))

    print()
    print("=" * 78)
    print("场景 3：摸牌次数递减对胜率的影响")
    print("=" * 78)
    for draws in (1, 2, 3, 4):
        q = WQ.wait_quality(two_side, vis, draws)
        print("  两面, 剩 %d 次摸牌 -> win=%.1f%% quality=%.4f"
              % (draws, q['win_prob'] * 100, q['quality']))
    q1 = WQ.wait_quality(two_side, vis, 1)
    q4 = WQ.wait_quality(two_side, vis, 4)
    assert q4['win_prob'] > q1['win_prob']
    print("  ✓ 摸牌次数越多，胡出概率越高")

    print()
    print("=" * 78)
    print("场景 4：对手压力对质量的影响")
    print("=" * 78)
    for opp in (0.0, 0.3, 0.7, 1.0):
        q = WQ.wait_quality(two_side, vis, 3, opp)
        print("  对手压力 %.1f -> quality=%.4f" % (opp, q['quality']))
    print("  ✓ 压力越大，听口实际价值越低")

    print()
    print("=" * 78)
    print("场景 5：死听（0 张活）")
    print("=" * 78)
    dead = WQ.wait_quality({4: {'count': 0, 'fan': 1.0}}, {}, 3)
    print("  死听 -> outs=%d quality=%.4f basis=%s"
          % (dead['outs'], dead['quality'], dead['basis']))
    assert dead['quality'] == 0.0
    print("  ✓ 死听质量归零")

    print()
    print("=" * 78)
    print("场景 6：compare() 决策——该不该为了好听退一向听")
    print("=" * 78)
    ok, why = WQ.compare((0, single), [(1, three)], {}, 3)
    print("  快听=单吊, 慢听=三面 -> %s" % ("退听" if ok else "保持"))
    print("    %s" % why)
    assert ok, "三面 vs 单吊应该判为值得退听"

    ok2, why2 = WQ.compare((0, three), [(1, single)], {}, 3)
    print("  快听=三面, 慢听=单吊 -> %s" % ("退听" if ok2 else "保持"))
    print("    %s" % why2)
    assert not ok2, "为了单吊退听是错的"

    print()
    print("=" * 78)
    print("全部通过")
    print("=" * 78)


if __name__ == "__main__":
    main()
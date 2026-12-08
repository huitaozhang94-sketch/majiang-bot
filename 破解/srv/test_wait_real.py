# -*- coding: utf-8 -*-
"""真实牌型验证：单吊/绝张 与 多面听 的质量差，以及该不该退听"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import mj_engine as E
import wait_quality as WQ
import decision_value as V


def st(**kw):
    s = {'my_index': 0, 'dingque_suit': 2, 'melds': [], 'opponent_melds': {},
         'room_options': {}, 'remaining_tiles': 40, 'won_players': []}
    s.update(kw)
    return s


def show_ready(title, codes, state):
    h = codes
    xt = E.xiangting(h, 0)
    vis = V.inventory(h, state)
    pool = sum(max(0, 4 - vis.get(c, 0)) for c in range(27))
    print("-" * 76)
    print("%s" % title)
    print("  手牌 %s  向听=%d  未见池=%d" % (h, xt, pool))
    if xt != 0:
        print("  (不是听牌)")
        return None
    waits = V.live_waits(h, 0, state, vis)
    q = WQ.wait_quality(waits, vis, 3, 0.0)
    print("  听口 %s" % {k: v['count'] for k, v in waits.items()})
    print("  outs=%d spread=%d win=%.1f%% quality=%.4f"
          % (q['outs'], q['spread'], q['win_prob'] * 100, q['quality']))
    return q


def main():
    print("=" * 76)
    print("对比：单吊 1 张 vs 三面 5 张（同样 3 次摸牌）")
    print("=" * 76)

    # 单吊：11223344556m78s 的变体，只听 1 种
    # [1,5,6,7,20,21,22,23,24,25,26,26,26] 听 [1] —— 单吊
    s1 = st()
    q_single = show_ready("单吊（只听 1 种，活牌少）",
                          [1, 5, 6, 7, 20, 21, 22, 23, 24, 25, 26, 26, 26], s1)

    # 三面：11223344556m789s 听 [0,1,3,4,6]
    q_multi = show_ready("多面（听 5 种）",
                         E.parse_hand("11223344556m789s"), s1)

    if q_single and q_multi:
        print()
        print("  >>> 质量比 %.4f / %.4f = %.2f 倍" %
              (q_multi['quality'], q_single['quality'],
               q_multi['quality'] / max(q_single['quality'], 1e-9)))
        print("  >>> 胡出概率 %.1f%% vs %.1f%%" %
              (q_multi['win_prob'] * 100, q_single['win_prob'] * 100))

    print()
    print("=" * 76)
    print("严重场景：听口全部绝张（场上已见满）")
    print("=" * 76)
    s2 = st()
    h2 = [1, 5, 6, 7, 20, 21, 22, 23, 24, 25, 26, 26, 26]
    vis2 = V.inventory(h2, s2)
    waits2 = V.live_waits(h2, 0, s2, vis2)
    print("  正常   %s -> quality=%.4f" %
          ({k: v['count'] for k, v in waits2.items()},
           WQ.wait_quality(waits2, vis2, 3)['quality']))
    # 手工把听口标成已被见 3 张
    vis_dead = dict(vis2)
    for code in waits2:
        vis_dead[code] = 3
    waits_dead = V.live_waits(h2, 0, s2, vis_dead)
    qd = WQ.wait_quality(waits_dead, vis_dead, 3)
    print("  绝张   %s -> quality=%.4f (win=%.1f%%)" %
          ({k: v['count'] for k, v in waits_dead.items()},
           qd['quality'], qd['win_prob'] * 100))

    print()
    print("=" * 76)
    print("project_quality：一向听牌型的期望听口质量")
    print("=" * 76)
    for label, s in (("11223344556m78s", "11223344556m78s"),
                     ("12345678m2345s", "12345678m2345s"),
                     ("123456789m235s", "123456789m235s")):
        h = E.parse_hand(s)
        if len(h) != 13:
            print("  %-20s %d张 跳过" % (label, len(h)))
            continue
        xt = E.xiangting(h, 0)
        state = st()
        vis = V.inventory(h, state)
        if xt != 1:
            print("  %-20s 向听=%d 跳过" % (label, xt))
            continue
        proj = WQ.project_quality(h, 0, state, vis, 3, None)
        if proj:
            print("  %-20s 期望质量=%.4f 上听概率=%.1f%% 最佳=%s"
                  % (label, proj['quality'], proj['ready_p'] * 100,
                     {k: v for k, v in proj['best_wait'].items() if k != 'waits'}))
            print("      %-16s 听口 %s" % ("", proj['best_wait']['waits']))
        else:
            print("  %-20s 无可用投影" % label)

    print()
    print("=" * 76)
    print("决策：单吊快听 vs 三面慢听（该不该退）")
    print("=" * 76)
    h_single = [1, 5, 6, 7, 20, 21, 22, 23, 24, 25, 26, 26, 26]
    state = st()
    vis = V.inventory(h_single, state)
    fast = V.live_waits(h_single, 0, state, vis)
    ok, why = WQ.compare((0, fast), [(1, {0: {'count': 4, 'fan': 1.0},
                                         1: {'count': 3, 'fan': 1.0},
                                         3: {'count': 4, 'fan': 1.0},
                                         4: {'count': 4, 'fan': 1.0},
                                         6: {'count': 4, 'fan': 1.0}})], vis, 3)
    print("  结论: %s" % ("退听换三面" if ok else "保持单吊"))
    print("  依据: %s" % why)


if __name__ == "__main__":
    main()
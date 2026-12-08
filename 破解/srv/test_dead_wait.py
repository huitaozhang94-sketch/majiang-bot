# -*- coding: utf-8 -*-
"""验证：死听时 decider 是否会退听"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "engine"))

import mj_engine as E
import decision_value as V
import decider


def tile(c):
    return {'suit': c // 9, 'rank': c % 9 + 1}


def st(rem=60, dq=1):
    return {'my_index': 0, 'dingque_suit': dq, 'melds': [], 'opponent_melds': {},
            'room_options': {}, 'remaining_tiles': rem, 'won_players': [],
            'is_my_turn': True, 'has_drawn': True}


def analyze(h, label, rem=60, dq=1):
    print("=" * 74)
    print("%s   手牌(%d张) %s" % (label, len(h), h))
    print("  向听(14张) = %d" % E.xiangting(h, 0))
    s = st(rem, dq)
    vis = V.inventory(h, s)
    for t in sorted(set(h)):
        rest = list(h); rest.remove(t)
        xt = E.xiangting(rest, 0)
        if xt == 0:
            w = V.live_waits(rest, 0, s, vis)
            outs = sum(x['count'] for x in w.values())
            print("    打%-3d -> 听%s  实活%d张" % (t, {k: v['count'] for k, v in w.items()}, outs))
        elif xt == 1:
            continue
    body = {'state': dict(s, hand=[tile(c) for c in h]), 'available': ['discard']}
    r = decider.decide_state(body)
    an = r.get('analysis') or {}
    wq = an.get('wait_quality') or {}
    print("  决策: %s %s" % (r.get('action_type'), r.get('tile_label')))
    print("  relaxed=%s" % wq.get('relaxed'))
    print("  fast win=%s  waits=%s" % ((wq.get('fast') or {}).get('win_prob'), wq.get('fast_waits')))
    print("  slow win=%s  tile=%s" % ((wq.get('slow') or {}).get('win_prob'), wq.get('slow_tile')))
    print("  reason: %s" % wq.get('reason'))
    return r, wq


def main():
    # 1) 死听：听 0 但手里 3 张 0，实活 0 张
    #    13 张死听形态 000 11 22 12 12 20 20 26 26 + 一张可打的
    h1 = [0, 0, 0, 1, 1, 2, 2, 12, 12, 20, 20, 26, 26, 4]
    analyze(h1, "情况1：打 4 后死听（听0但已持3张）")

    # 2) 对比：正常多面听
    h2 = E.parse_hand("11223344556m789s")
    analyze(h2, "情况2：五面听 12 张活口")

    # 3) 单吊 4 张活口 vs 退一路 26 张
    h3 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 18, 18, 19, 19, 4]
    analyze(h3, "情况3：对倒听 4 张活口")


if __name__ == "__main__":
    main()
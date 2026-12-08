# -*- coding: utf-8 -*-
"""
race_model.py — 逐轮竞速模型（正确的一手牌收益模型）

为什么需要：
    之前把「我胡」和「对手胡」当独立事件，两个概率都算到 80%，合计 160%。
    实际一手牌只有一家能胡，必须是竞速关系。

模型（逐轮推进，精确概率）：
    状态：还没人胡
    每一轮按座位顺序进行：
        自己：摸 1 张，命中听口概率 p_me = outs/pool，命中则我胡
              未命中：我打 1 张，若对手听这张，他点炮给我 → 我胡
        对家 1/2/3：各摸 1 张（命中他自己的听口 p_opp），命中则他胡
                     未命中：他打 1 张，若命中我的听口 → 我点炮胡
    直到牌墙摸完（流局）或有人胡。

输出：
    p_i_win       我胡的概率
    p_opp_win     对手胡的概率
    p_draw        流局概率（三者相加 = 1）
    ev_i          我的期望倍底分
    ev_opp_minus  对手胡时我损失的期望
    net           净期望
"""


def simulate_hand(my_outs, my_pool, my_mult, opp_tenpai_list,
                  opp_mult=4.0, tiles_left=30, my_seat=0,
                  deal_in_discount=0.30, ron_discount=0.30):
    """逐轮竞速。

    my_outs            : 我的活听口张数
    my_pool            : 我的未见牌池
    my_mult            : 我胡时平均倍数
    opp_tenpai_list    : 每个对手的「已听牌概率」列表（0~1）
                         注意这是概率，不是张数。对手是否真听牌未知。
    opp_mult           : 对手胡牌平均倍数
    tiles_left         : 牌墙剩余张数
    deal_in_discount   : 对手扣牌折扣（他们不一定打我的听口）
    ron_discount       : 我扣牌折扣（我也不一定打他们的听口）
    """
    n_opp = len(opp_tenpai_list)
    if n_opp == 0:
        return {"p_i_win": 0.0, "p_opp_win": 0.0, "p_draw": 1.0,
                "ev_i": 0.0, "ev_opp": 0.0, "net": 0.0}

    # 每个对手的「听口活张」估成 4 张（典型两面听），再乘听牌概率
    opp_outs = [4.0 * max(0.0, min(1.0, t)) for t in opp_tenpai_list]
    pool = max(10, my_pool)

    # 每轮 4 人各摸 1 张
    rounds = max(0, tiles_left // (n_opp + 1))

    p_nobody_yet = 1.0          # 到当前轮为止无人胡
    p_i_win = 0.0
    p_opp_win = 0.0

    for r in range(rounds):
        if p_nobody_yet < 1e-9:
            break

        # ---- 我的回合 ----
        p_me_zimo = min(1.0, my_outs / pool) if my_outs > 0 else 0.0
        # 我打出一张后，对手是否点炮给我（我点炮胡）
        p_me_ron = min(1.0, my_outs / pool) * (1.0 - deal_in_discount) * n_opp * 0.33
        p_me_hit = 1.0 - (1.0 - p_me_zimo) * (1.0 - p_me_ron)
        p_i_win += p_nobody_yet * p_me_hit
        p_nobody_yet *= (1.0 - p_me_hit)

        # ---- 每个对手的回合 ----
        for oi in range(n_opp):
            if p_nobody_yet < 1e-9:
                break
            o_outs = opp_outs[oi]
            p_o_zimo = min(1.0, o_outs / pool) if o_outs > 0 else 0.0
            # 他们打出牌，我若听这张就点炮给他
            p_o_ron = min(1.0, o_outs / pool) * (1.0 - ron_discount) * 0.33
            p_o_hit = 1.0 - (1.0 - p_o_zimo) * (1.0 - p_o_ron)
            p_opp_win += p_nobody_yet * p_o_hit
            p_nobody_yet *= (1.0 - p_o_hit)

        # 每轮后牌墙减少
        pool = max(5, pool - (n_opp + 1))

    p_draw = p_nobody_yet

    ev_i = p_i_win * my_mult
    ev_opp = p_opp_win * opp_mult

    return {
        "p_i_win": round(p_i_win, 4),
        "p_opp_win": round(p_opp_win, 4),
        "p_draw": round(p_draw, 4),
        "p_sum": round(p_i_win + p_opp_win + p_draw, 4),
        "ev_i": round(ev_i, 4),
        "ev_opp": round(ev_opp, 4),
        "net": round(ev_i - ev_opp, 4),
        "rounds": rounds,
    }


if __name__ == "__main__":
    print("=" * 76)
    print("竞速模型验证：一手牌只有一家能胡（三者相加必须 = 1）")
    print("=" * 76)
    print("%-38s %-8s %-8s %-8s %-8s" % ("场景", "我胡", "对手胡", "流局", "合计"))
    print("-" * 76)
    for label, outs, pool, tiles, opps in (
        ("活4张 池94 剩30张墙 对手tenpai=.3", 4, 94, 30, [0.3, 0.3, 0.3]),
        ("活8张 池94 剩30张墙 对手tenpai=.3", 8, 94, 30, [0.3, 0.3, 0.3]),
        ("活4张 池94 剩30张墙 对手tenpai=.1", 4, 94, 30, [0.1, 0.1, 0.1]),
        ("活4张 池94 剩30张墙 对手tenpai=.6", 4, 94, 30, [0.6, 0.6, 0.6]),
        ("活4张 池40 剩15张墙 对手tenpai=.3", 4, 40, 15, [0.3, 0.3, 0.3]),
    ):
        r = simulate_hand(outs, pool, 4.0, opps, tiles_left=tiles)
        print("%-38s %-8.3f %-8.3f %-8.3f %-8.3f"
              % (label, r["p_i_win"], r["p_opp_win"], r["p_draw"], r["p_sum"]))
    print()
    print("净期望（我胡收入 - 对手胡损失）：")
    for label, outs, pool, tiles, opps in (
        ("活4张 tenpai=.1", 4, 94, 30, [0.1, 0.1, 0.1]),
        ("活4张 tenpai=.3", 4, 94, 30, [0.3, 0.3, 0.3]),
        ("活8张 tenpai=.3", 8, 94, 30, [0.3, 0.3, 0.3]),
        ("活8张 tenpai=.15", 8, 94, 30, [0.15, 0.15, 0.15]),
    ):
        r = simulate_hand(outs, pool, 4.0, opps, tiles_left=tiles)
        print("  %-20s EV我 %.3f  损失 %.3f  净 %+.3f"
              % (label, r["ev_i"], r["ev_opp"], r["net"]))
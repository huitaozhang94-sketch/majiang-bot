# -*- coding: utf-8 -*-
"""
win_model.py — 完整的胡出概率模型（自摸 + 点炮）

之前 wait_quality.win_prob 只算自摸：
    自摸概率 = 1 - ∏(pool-outs-i)/(pool-i)      i=0..draws-1

漏掉的部分：三家对手每轮各打一张，任意一家打出你的听口，你就能点炮胡。
所以完整胡出概率 = 1 - P(自摸没中) × P(三家都没打出)

点炮部分的估算：
    每轮对手打出的牌里，命中你听口的概率 = outs / pool_of_their_view
    对手视角的牌池 ≈ 自己未见牌池（近似，双方信息基本对称）
    一圈 = 3 家各打 1 张，所以一圈命中概率 ≈ 1 - (1 - outs/pool)^3
    draws 轮摸牌 ≈ draws 圈对手打牌（自己摸牌时别人也在打）

合并：
    P(胡) = 1 - (1-P自摸) × (1-P点炮)
"""
import math


def _self_draw_prob(outs, pool, draws):
    if outs <= 0 or pool <= 0 or draws <= 0:
        return 0.0
    outs = min(outs, pool)
    miss = 1.0
    for i in range(min(int(draws), pool)):
        miss *= max(0.0, (pool - outs - i)) / max(1.0, (pool - i))
    return 1.0 - miss


def _ron_prob(outs, pool, rounds, opponents=3, deal_in_discount=1.0):
    """点炮概率：每轮 opponents 家各打一张。

    deal_in_discount :
        不是所有打出听口的牌都会打出来 —— 对手会扣牌。
        1.0 = 完全随机打
        0.55 = 实测约一半的听口牌会被对手扣住（保守）
    """
    if outs <= 0 or pool <= 0 or rounds <= 0:
        return 0.0
    p_one = min(1.0, outs / pool) * deal_in_discount
    p_round_miss = (1.0 - p_one) ** opponents
    miss = p_round_miss ** int(rounds)
    return 1.0 - miss


def win_probability(outs, pool, draws, opponents=3,
                    deal_in_discount=0.55, ron_weight=1.0):
    """完整胡出概率 = 自摸 or 点炮（互斥事件取并集）

    outs              : 活听口张数
    pool              : 未见牌总数
    draws             : 剩余自有摸牌次数
    opponents         : 对手数
    deal_in_discount  : 对手扣牌折扣（0.55 保守）
    ron_weight        : 点炮权重（0 = 只自摸，1 = 完整）
    """
    p_zimo = _self_draw_prob(outs, pool, draws)
    p_ron = _ron_prob(outs, pool, draws, opponents, deal_in_discount) * ron_weight
    # 两者可能重叠（同一张牌自己摸到 vs 别人打出，不会同时发生）
    return 1.0 - (1.0 - p_zimo) * (1.0 - p_ron)


def breakdown(outs, pool, draws, opponents=3, deal_in_discount=0.55):
    p_z = _self_draw_prob(outs, pool, draws)
    p_r = _ron_prob(outs, pool, draws, opponents, deal_in_discount)
    return {
        "p_zimo": p_z,
        "p_ron": p_r,
        "p_total": 1.0 - (1.0 - p_z) * (1.0 - p_r),
    }


if __name__ == "__main__":
    print("对比：只自摸 vs 自摸+点炮")
    print("%-28s %-10s %-10s %-10s" % ("场景", "自摸", "点炮", "合计"))
    print("-" * 62)
    for label, outs, pool, draws in (
        ("活4张 池94 剩4摸", 4, 94, 4),
        ("活4张 池94 剩8摸", 4, 94, 8),
        ("活8张 池94 剩4摸", 8, 94, 4),
        ("活8张 池94 剩8摸", 8, 94, 8),
        ("活12张 池94 剩6摸", 12, 94, 6),
        ("活2张 池40 剩6摸", 2, 40, 6),
        ("活5张 池40 剩6摸", 5, 40, 6),
    ):
        b = breakdown(outs, pool, draws)
        print("%-28s %-10.1f%% %-10.1f%% %-10.1f%%"
              % (label, b["p_zimo"] * 100, b["p_ron"] * 100, b["p_total"] * 100))
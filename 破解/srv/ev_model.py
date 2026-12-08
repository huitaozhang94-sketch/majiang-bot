# -*- coding: utf-8 -*-
"""
ev_model.py — 期望收益模型（倍底分），用于替代「只看胡出概率」的排序

房间参数（实测 room_options）：
    byFengDing = 5        封顶 5 番 -> 32 倍底分
    byZiMoJiaBei = 2      自摸加番
    byMenQingZhongZhang=1 门清中张
    byDuiDuiHu2Fan = 1    对对胡 2 番
    byHuJueZhangJiaFan=1  胡绝张加番
    byKaXinWu = 1         卡心五
    byJinGouDiao = 1      金钩钓
    byPlayerCount = 4     4 人

⚠ 单位说明：
    mj_engine.calc_fan 返回的 'fan' 字段实际是「倍数」，不是「番数」
    （engine/mj_engine.py:596 注释：返回 {'fan': 倍数, ...}）
    实测：七对=8倍，龙七对=16倍，一条龙+门清=8倍，平胡=1倍。
    所以「倍底分 = fan 原值」，封顶 32。绝不能再取 2^n。

口径：
    倍底分 = min(fan, 32)            ← byFengDing=5 封顶 32 倍
    点炮：只放炮者 1 家付
    自摸：其余 3 家各付（byZiMoJiaBei=2 时番数 +1）

决策目标（净收益）：
    期望倍底分 = win_prob × 倍底分
    ← 这是「这一次上听，最终能拿到多少倍底分」的期望
    对同一手牌的不同出牌选择，比较这个值。

金额换算：
    1 倍底分 = 1 元（底分由房间设定，默认 1 元）
    净收益目标 = 累计期望倍底分 > 100
"""
import math

MULTIPLIER_CAP = 32      # byFengDing=5 -> 封顶 32 倍
FAN_CAP = 5
PLAYER_COUNT = 4
ZIMO_ADD_FAN = 1         # byZiMoJiaBei=2（实际是倍数 ×2，保留常量供参考）


def fan_to_multiplier(fan, cap=MULTIPLIER_CAP):
    """fan 已是倍数量纲 -> 封顶后的倍底分。

    注意：mj_engine.calc_fan 的 'fan' 字段是倍数（七对=8，龙七对=16），
    不是番数。这里不做 2^n 变换。
    """
    if fan is None:
        return 1
    try:
        fan = float(fan)
    except (TypeError, ValueError):
        return 1
    if fan <= 0:
        return 1
    return min(fan, cap)


def expected_multiplier(win_prob, fan, self_draw=False,
                        payers=PLAYER_COUNT - 1, cap=MULTIPLIER_CAP):
    """期望倍底分。

    win_prob : 未来剩余摸牌内胡出的概率（0~1）
    fan      : 该听口胡牌时的番数
    self_draw: True 表示按自摸计算（番数 +ZIMO_ADD_FAN，payer 数 3）
    payers   : 自摸时付款方数（默认 3）
    """
    if not win_prob or win_prob <= 0:
        return 0.0
    f = float(fan or 1)
    if self_draw:
        f *= 2.0          # byZiMoJiaBei=2：自摸加一档 = 倍数 ×2
    mult = fan_to_multiplier(f, cap)
    n_pay = payers if self_draw else 1
    return float(win_prob) * mult * n_pay


def ev_of_waits(win_prob, waits, self_draw_share=0.0,
                payers=PLAYER_COUNT - 1, cap=MULTIPLIER_CAP):
    """按听口分布算期望倍底分。

    waits : {code: {'count': n, 'fan': f}}
    self_draw_share : 0~1，自摸占比（不确定时取 0 保守）
    点炮部分只算 1 家，自摸部分算 payers 家。
    """
    if not waits or not win_prob or win_prob <= 0:
        return 0.0
    total = sum(max(0, int(v.get('count') or 0)) for v in waits.values())
    if total <= 0:
        return 0.0
    ev = 0.0
    for v in waits.values():
        n = max(0, int(v.get('count') or 0))
        if not n:
            continue
        share = n / total
        fan = float(v.get('fan') or 1.0)
        mult = fan_to_multiplier(fan, cap)
        # 点炮：1 家付
        ev += win_prob * share * mult * (1.0 - self_draw_share) * 1
        # 自摸：payers 家付，倍数 ×2（byZiMoJiaBei=2）
        mult_z = fan_to_multiplier(fan * 2.0, cap)
        ev += win_prob * share * mult_z * self_draw_share * payers
    return ev


def score_ready_candidate(win_prob, ukeire, wait_value, self_draw_share=0.0,
                          cap=MULTIPLIER_CAP):
    """简版：只有聚合量时的期望倍底分估计。

    wait_value 已 = Σ(张数 × 番数)，所以平均番数 = wait_value / ukeire。
    但期望倍底分要对番数取 2 的幂后再平均，与算术平均不同：
        2^avg_fan  <  avg(2^fan)
    所以这里用「平均番数」近似，结果偏保守，可用于同一局面内排序。
    """
    if not win_prob or win_prob <= 0 or not ukeire:
        return 0.0
    avg_fan = float(wait_value or 0) / max(1, ukeire)
    if avg_fan <= 0:
        avg_fan = 1.0
    mult = fan_to_multiplier(avg_fan, cap)
    return (float(win_prob) * mult * (1.0 - self_draw_share)
            + float(win_prob) * fan_to_multiplier(avg_fan * 2.0, cap)
            * self_draw_share * (PLAYER_COUNT - 1))


def net_target_reached(total_ev, target=100.0, base_yuan=1.0):
    """判断累计期望是否达标"""
    return {
        'total_ev': total_ev,
        'total_yuan': total_ev * base_yuan,
        'target': target,
        'reached': total_ev * base_yuan >= target,
        'gap': max(0.0, target - total_ev * base_yuan),
    }
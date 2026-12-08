#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
decider.py — /decide_state 的本地实现：把客户端上送的对局状态喂给 mj_engine，回动作。

入参（客户端 comms/remote_decider.serialize_state 产出，字段名逐一对应）:
    state.hand        [{"suit":"wan|tong|tiao","rank":1..9}, ...]
    state.melds       [{"type":"peng|gang|chi","tiles":[...],"from_who":0}]
    state.discards    {"0":[...], "1":[...]}
    state.river       [...]                 本家牌河
    state.my_index    座位号
    state.is_my_turn  bool
    state.dingque_suit 0=万 1=筒 2=条 或 null
    state.pending_actions ["peng","gang","hu",...]
    state.pending_tile {suit,rank}          被碰/杠/胡的那张
    available         ["discard","peng","gang","hu","guo","dingque",...]

回包（客户端 _apply_analysis + _remote_decide 消费）:
    action_type  discard|peng|gang|hu|zimo|guo|wait|dingque|dingquewan|dingquetong|dingquetiao
    tile_label   "Tile(wan,1)"   （discard 必填）
    analysis.shanten / waits / an_gang_candidates / fan_potential

牌码口径:
    引擎  万 0-8 / 筒 9-17 / 条 18-26
    协议  wan=0 / tiao=1 / tong=2（只用于 tile_label 与牌码互转）
"""
import os
import sys
from itertools import combinations
from functools import lru_cache
from time import monotonic

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))

import mj_engine as E
from tile_state import visible_counts, tile_code
import decision_value as V
import seven_pairs as Q
import strategy_value as S
import advice_text as A
try:
    import wait_quality as WQ
except ImportError:
    WQ = None

# 已听牌排序：番数幂次（保留兼容，实际已改用期望倍底分 _expected_multiplier）
WQ_FAN_POWER = 0.7
# 已听牌时点炮压力的权重（pressure 已归一到 0~1，乘 attack 同量纲）
# 取值依据 564 个真实已听牌局面扫描，train/valid 双集一致：0.25~0.40 最优
WQ_READY_PRESSURE_WEIGHT = 0.30

# ---- 房间赔付口径（实测 room_options: byFengDing=5, byZiMoJiaBei=2, byPlayerCount=4）----
EV_MULT_CAP = 32            # 封顶 32 倍底分
EV_PLAYER_COUNT = 4         # 4 人局
EV_ZIMO_ADD_FAN = 1         # 自摸加 1 番
EV_SELF_DRAW_SHARE = 0.0    # 自摸占比；不确定时取 0（保守，只算点炮 1 家）
import chance_analysis as CH
import continuation_search as CS
import rl_runtime as RL
import fan_width as FW
import manual_strategy as MS
import wait_inventory as WI
import big_hand_strategy as BH
import room_rules as RR

SUITS = {
    "wan": 0,
    "tong": 1,
    "tiao": 2,
}
ENG_OFFSET = {"wan": 0, "tong": 9, "tiao": 18}   # 引擎花色段起点
SUIT_ORDER_DEFAULT = ("wan", "tong", "tiao")


# ---------------- 基础转换 ----------------

def tile_to_engine(t):
    return tile_code(t)


def engine_to_tile(code):
    """引擎码 -> (suit, rank)"""
    if code is None or code < 0 or code > 26:
        return None, None
    if code < 9:
        return "wan", code + 1
    if code < 18:
        return "tong", code - 9 + 1
    return "tiao", code - 18 + 1


def label_of(code):
    s, r = engine_to_tile(code)
    if s is None:
        return ""
    return "Tile(%s,%d)" % (s, r)


def hand_from_state(state):
    out = []
    for t in state.get("hand") or []:
        c = tile_to_engine(t)
        if c is not None:
            out.append(c)
    return out


def meld_k_from_state(state):
    """副露组数：客户端 melds 里的每组占 1 个面子位"""
    return len(state.get("melds") or [])


def dingque_of(state):
    """0=万 1=筒 2=条 -> 引擎花色名"""
    d = state.get("dingque_suit")
    if d in (0, 1, 2):
        return ("万", "筒", "条")[d]
    return None


def _hu_suits_ok(hand, state, extra=None):
    codes = list(hand) + ([] if extra is None else [extra])
    for meld in state.get("melds") or []:
        codes.extend(c for t in meld.get("tiles", []) if (c := tile_code(t)) is not None)
    suits = {c // 9 for c in codes}
    dq = state.get("dingque_suit")
    return len(suits) <= 2 and (dq not in (0, 1, 2) or dq not in suits)


def _pung_codes(state):
    out = set()
    for meld in state.get("melds") or []:
        codes = [tile_code(t) for t in meld.get("tiles", [])]
        if str(meld.get("type", "")).lower() in ("peng", "pong", "碰") and len(codes) == 3 and len(set(codes)) == 1 and codes[0] is not None:
            out.add(codes[0])
    return out


# ---------------- 决策主体 ----------------

# Default to a validated available win while reporting its value and chasing
# costs. Passed-win restrictions and full continuation EV are not certified;
# an arbitrary minimum multiplier must not silently discard legal wins.


def _wait(reason):
    # The native client maps BOTH pass and guo to btn_guo. An unmapped wait
    # passes through the coordinate mapper and executor without any click.
    return {"action_type": "wait", "decider": "local", "reason": reason,
            "analysis": {"warning": reason}}


def _offered_tile(state, actions, hand, meld_k):
    """Recover only a consistent, unique opponent offer from a response snapshot.

    The current client omits pending_tile. Its ordered river and per-seat last
    discards provide two independent views of the offer. Ambiguous/stale views
    must wait for another frame instead of guessing a tile from our own hand.
    """
    for key in ("pending_tile", "last_tile"):
        if state.get(key) is not None:
            return tile_to_engine(state[key]), key
    if not actions.intersection({"peng", "gang", "hu", "tang"}):
        return None, "no_response_menu"
    if state.get("is_my_turn") is not False or len(hand) + 3 * meld_k != 13:
        return None, "not_opponent_response"
    river = state.get("river") or []
    candidate = tile_to_engine(river[-1]) if river else None
    if candidate is None or hand.count(candidate) >= 4:
        return None, "no_valid_river_tile"
    my_seat = state.get("my_index")
    if my_seat is None:
        return None, "unknown_seat"
    matching = []
    for seat, tiles in (state.get("discards") or {}).items():
        if tiles and tile_to_engine(tiles[-1]) == candidate:
            matching.append(str(seat))
    if len(matching) != 1 or matching[0] == str(my_seat):
        return None, "ambiguous_river_owner"
    return candidate, "river+opponent_discard"


def _apply_fan_width(body, response):
    """Apply the tested overlay only to an unambiguous automatic discard."""
    state = body.get('state') or {}
    plan = body.get('manual_plan')
    if (response.get('action_type') != 'discard' or state.get('is_my_turn') is not True
            or body.get('use_rl') is True
            or (plan is not None and (not isinstance(plan, dict) or plan.get('mode') != 'auto'))):
        return response
    available = body.get('available')
    if not isinstance(available, (list, tuple)) or {str(x).lower() for x in available} != {'discard'}:
        return response
    for field in ('pending_actions', 'pending', 'actions'):
        value = state.get(field)
        if value is not None and (not isinstance(value, (list, tuple))
                or set(str(x).lower() for x in value) - {'discard'}):
            return response
    controls = body.get('big_hand')
    if controls is not None and BH._settings(controls) != {'level': 2, 'step_penalty': .5, 'min_draws': 8}:
        return response
    hand = hand_from_state(state)
    matches = [code for code in set(hand) if label_of(code) == response.get('tile_label')]
    if len(matches) != 1:
        return response
    try:
        result = FW.choose(state, matches[0], deadline=monotonic() + .45)
        code = result.get('tile')
        if not result.get('changed') or type(code) is not int or code not in hand or code == matches[0]:
            return response
        new = _discard_resp(code, hand, meld_k_from_state(state), state=state)
        new['reason'] = '清缺后一向听：比较下一摸活听与基础番值结构，并限制公开风险'
        new['analysis']['fan_width_policy'] = result
        return new
    except Exception:
        return response


def decide_state(body):
    body=RR.bind(body)
    rl_context = RL.resolve(body)
    manual = body.get('manual_plan')
    if manual is not None and (not isinstance(manual, dict) or manual.get('mode') != 'auto'):
        rl_context = dict(rl_context, model=None, status=dict(rl_context['status'],
            used=False, state='manual_plan', message='人工路线优先，本次不由训练模型改选。'))
    response = _decide_state(body, rl_context)
    response = BH.apply_big_hand(body, response)
    big_policy = (response.get('analysis') or {}).get('big_hand_policy')
    ming_policy = (response.get('analysis') or {}).get('ming_call_comparison')
    ming_action = (response.get('action_type'),response.get('tile_label'))
    response = _apply_fan_width(body, response)
    if big_policy is not None and (response.get('analysis') or {}).get('fan_width_policy', {}).get('changed'):
        big_policy = dict(big_policy, changed=False, reason='原大牌选择已交由活听与番值比较继续筛选')
    response = MS.apply_manual_plan(body, response)
    analysis = response.get('analysis')
    if not isinstance(analysis, dict):
        analysis = {}; response['analysis'] = analysis
    if big_policy is not None:
        analysis['big_hand_policy'] = big_policy
    if ming_policy is not None and ming_action == (response.get('action_type'),response.get('tile_label')):
        analysis['ming_call_comparison']=ming_policy
    analysis['rl'] = dict(rl_context['status'])
    if response.get('action_type') == 'peng':
        try:
            analysis['call_pattern_cost'] = _describe_pung_cost(body, response)
        except (ValueError, TypeError, KeyError):
            analysis['call_pattern_cost'] = {'status':'incomplete_state'}
    if response.get('action_type') in ('hu', 'zimo'):
        try:
            analysis['hu_value'] = _describe_win_value(body, response)
        except (ValueError, TypeError, KeyError):
            analysis['hu_value'] = {'status': 'incomplete_state', 'pass_expected_value': None}
    try:
        analysis['wait_inventory'] = WI.describe(body, response)
    except (ValueError, TypeError, KeyError):
        analysis['wait_inventory'] = {'status': 'unavailable', 'display_text': '当前库存同步不足，暂不报剩余张数。'}
    try:
        chances = CH.describe_chances(body, response)
        if chances:
            analysis['chance_analysis'] = chances
        elif response.get('action_type') == 'discard':
            analysis['chance_analysis'] = {'unavailable': True}
    except (ValueError, TypeError, KeyError):
        analysis['chance_analysis'] = {'unavailable': True}
    try:
        analysis['explanation'] = A.describe(body, response)
    except Exception:
        analysis['explanation'] = '选择理由：' + A.human(response.get('reason') or '请结合手牌和风险人工核对本次建议。')
    rule_status = (analysis.get('hu_value') or {}).get('room_rules_status') or {}
    if rule_status.get('status') == 'missing':
        analysis['explanation'] = rule_status['message'] + '\n' + analysis['explanation'][:400]
    if analysis['rl'].get('requested'):
        prefix = analysis['rl'].get('message', 'RL：按规则处理当前动作。') + '\n'
        analysis['explanation'] = prefix + analysis['explanation'][:max(0, 480-len(prefix))]
    return response


def _describe_pung_cost(body, response):
    """Known eligibility losses and actual live-wait fan, never speculative fan."""
    state=body.get('state') or {};hand=hand_from_state(state);mk=meld_k_from_state(state)
    menu=set(body.get('available') or [])|set(state.get('pending_actions') or [])
    code,source=_offered_tile(state,menu|{'peng'},hand,mk)
    if code is None or label_of(code)!=response.get('tile_label'):return {'status':'incomplete_state'}
    normalized=list(hand);appended=len(hand)+3*mk==14 and code in hand
    if appended:normalized.remove(code)
    if len(normalized)+3*mk!=13 or normalized.count(code)<2:return {'status':'incomplete_state'}
    after,after_state=V.pung_state(normalized,code,state)
    lack=state.get('dingque_suit');forced={c for c in after if c//9==lack}
    options=[o for o in E.best_discards(after,mk+1,with_ukeire=False) if not forced or o['tile'] in forced]
    if not options:return {'status':'incomplete_state'}
    xt_before=E.xiangting(normalized,mk);xt_after=min(o['xiangting_after'] for o in options)
    visible=visible_counts(state)
    if source!='river+opponent_discard' and not appended:visible[code]=min(4,visible.get(code,0)+1)
    before_waits=V.live_waits(normalized,mk,state,visible) if xt_before==0 else {}
    after_waits=[]
    if xt_after==0:
        for o in options:
            if o['xiangting_after']!=0:continue
            rest=list(after);rest.remove(o['tile'])
            after_waits.extend(V.live_waits(rest,mk+1,after_state,visible).values())
    closed=all(MS.MT._closed_group(m,state.get('my_index')) for m in state.get('melds') or [])
    switch=(state.get('room_options') or {}).get('byMenQingZhongZhang')
    return {'status':'complete','menqing_lost':closed and switch==1,
            'menqing_switch_confirmed':switch in (0,1),'seven_pairs_eligibility_lost':mk==0,
            'pairs_before':Q.profile(normalized,mk,state)['pairs'],
            'shanten_before':xt_before,'shanten_after':xt_after,
            'ready_fan_before':sorted({w['fan'] for w in before_waits.values()}) if xt_before==0 else None,
            'ready_fan_after':sorted({w['fan'] for w in after_waits}) if xt_after==0 else None,
            'after_discard_basis':'所有合法最小向听弃牌的活听番值范围；实际弃牌需再次比较',
            'room_limit':V.room_limit(state),
            'basis':'已知门清/七对资格和合法活听基础倍数；未听时不预报未来番数，不是完整净收益'}


def _describe_win_value(body, response):
    """Explain an available win, never inventing the EV of declining it.

    Current offered tiles count even if they are the fourth visible copy.
    Room caps, future opponents' hands and unmodelled passed-win restrictions
    cannot be inferred from a hand's base multiplier.
    """
    import defense as D
    import route as R
    state = body.get('state') or {}
    hand = hand_from_state(state); meld_k = meld_k_from_state(state)
    is_self = response.get('action_type') == 'zimo' or state.get('is_my_turn') is True
    merged = set(str(a).lower() for a in body.get('available') or [])
    merged.update(str(a).lower() for a in state.get('pending_actions') or [])
    offered, _ = _offered_tile(state, merged | {'hu'}, hand, meld_k)
    complete = list(hand)
    if len(hand) + 3 * meld_k == 13 and offered is not None:
        complete.append(offered)
    if (len(complete) + 3 * meld_k != 14 or not E.is_hu(complete, meld_k)
            or not V.legal_suits(complete, state)):
        return {'status': 'incomplete_state', 'pass_expected_value': None}
    current_code = tile_code(state.get('drawn_tile')) if is_self else offered
    win_kind = 'self_draw' if is_self else 'rob_kong' if V.is_rob_kong(state) else 'discard_win'
    value = V.winning_value(complete, meld_k, state, winning_tile=current_code,
                            win_kind=win_kind)
    # On an opponent discard, declining does not put the offered tile in hand.
    # Some snapshots already appended it; normalize back to the actual 13 hand.
    retained = list(hand)
    if not is_self and len(retained) + 3 * meld_k == 14 and offered in retained:
        retained.remove(offered)
    material = R.flush_material(retained, state)
    if material is None:
        route = {'status': 'blocked_by_mixed_melds',
                 'basis': '异门或未知副露不能证明清一色路线'}
    else:
        suit = (next(iter(material['meld_suits'])) if material['meld_suits'] else
                max(range(3), key=lambda s: sum(c // 9 == s for c in retained)))
        side = sum(c // 9 != suit for c in retained)
        route = {'status': 'already_single_suit' if side == 0 else 'requires_side_clearance',
                 'suit': suit, 'side_tiles': side,
                 'basis': '杂色张数是清除成本，不是清一色成功率或精确向听'}
        # Enumerate a narrow, auditable alternative: one own draw then clear
        # the only side tile and reach live, pure-suit ready. No pass EV claim.
        if not is_self and side == 1 and len(retained)+3*meld_k == 13:
            from tile_state import visible_counts
            vis = visible_counts(state)
            other = next(c for c in retained if c//9 != suit)
            candidates = []
            for draw in range(suit*9, suit*9+9):
                count = max(0, 4-vis.get(draw, 0))
                if not count: continue
                after = retained + [draw]; after.remove(other)
                consumed = dict(vis); consumed[draw] = vis.get(draw, 0)+1
                waits = V.live_waits(after, meld_k, state, visible=consumed)
                if not waits: continue
                candidates.append({'tile': label_of(draw), 'unseen': count,
                    'waits': {label_of(c): w['count'] for c,w in waits.items()},
                    'fan_min': min(w['fan'] for w in waits.values()),
                    'fan_max': max(w['fan'] for w in waits.values())})
            route['next_draw_ready'] = {'draws': candidates,
                'unseen_improving_upper': sum(r['unseen'] for r in candidates),
                'discard_side': label_of(other),
                'basis': '仅枚举下一次自摸后清杂色转活听；未见张含对手暗手，非成牌概率、过胡净收益或实际牌墙'}
    result = {'status': 'complete', 'base_fan': value['fan'], 'fan_name': value['name'],
            'win_kind': win_kind,
            'active_opponents': D.alive_opponents(state, state.get('my_index', 0)),
            'pass_offered': bool(merged & {'guo', 'pass'}), 'pass_expected_value': None,
            'flush_route': route,
            'basis': '基础牌型倍数；未合并自摸、封顶、场上付款人与杠分，非整局净收益',
            'pass_basis': '过手限制、他家先胡、点炮与流局代价未完整建模，不按倍数差自动过胡'}
    limit = V.room_limit(state)
    if not state.get('room_options'):
        result['room_rules_status'] = {'status': 'missing',
            'message': '房间规则未同步，当前仅显示已识别基础牌型；不能据此判断完整胡牌收分或过胡收益。'}
    if limit is not None:
        result['room_limit'] = limit
        result['known_pattern_per_payer_estimate'] = (
            min(value['fan'] * (2 if is_self else 1), limit['multiplier_cap'])
            if not is_self or limit['zimo_mode'] == 'add_fan' else None)
        result['room_value_basis'] = ('已识别牌型按当前已确认开关、自摸加番后封顶估算；'
                                      '特殊复合加番仍可能未完整识别，不是本局净收益。')
        estimate=result['known_pattern_per_payer_estimate']
        if estimate is not None:
            result['estimated_payer_count']=len(result['active_opponents']) if is_self else 1
            result['estimated_total_income']=estimate*result['estimated_payer_count']
    return result


def _decide_state(body, rl_context=None):
    state = body.get("state") or {}
    available = body.get("available") or []
    hand = hand_from_state(state)
    meld_k = meld_k_from_state(state)
    is_turn = bool(state.get("is_my_turn"))
    avail = [str(a).lower() for a in available]

    if state.get("game_over") or state.get("my_index") in (state.get("won_players") or []):
        return _wait("本家已胡或本局结束，等待新状态")

    # pending 从多处兜底取：客户端不同版本字段名不一致
    pending_raw = state.get("pending_actions") or state.get("pending") or []
    if not pending_raw and isinstance(state.get("actions"), (list, tuple)):
        pending_raw = state["actions"]
    pending = [str(a).lower() for a in pending_raw]

    # available 里也可能带响应类动作，合并进来
    RESP = {"peng", "gang", "hu", "zimo", "chi", "guo", "pass", "tang"}
    merged = set(pending) | (set(avail) & RESP)

    # A pong grants a discard, not a draw. A complete shape and a stale win
    # menu do not authorize self-draw in this explicitly identified phase.
    # Older clients omit has_drawn; retain their existing inference behavior.
    selfdraw_allowed = state.get('has_drawn') is not False
    if not selfdraw_allowed:
        merged.discard('zimo')
        avail = [a for a in avail if a != 'zimo']
    if is_turn and not selfdraw_allowed:
        merged.difference_update({'hu', 'zimo', 'tang'})
        avail = [a for a in avail if a not in ('hu', 'zimo', 'tang')]

    # 待处理的那张牌
    ptile, offer_source = _offered_tile(state, merged, hand, meld_k)
    if "tang" in merged:
        if is_turn and _hu_suits_ok(hand, state) and E.is_hu(hand, meld_k):
            return {"action_type": "zimo", "decider": "local", "reason": "tang按钮经牌型校验为自摸"}
        if ptile is None:
            return _wait("胡牌按钮待校验：当前来牌不明确，暂不点过")
        total = len(hand) + 3 * meld_k
        extra = ptile if total == 13 else None
        if (total in (13, 14) and (total == 13 or ptile in hand)
                and _hu_suits_ok(hand, state, extra) and _hu_hand(hand, meld_k, ptile)):
            return {"action_type": "hu", "tile_label": label_of(ptile), "decider": "local",
                    "reason": "tang按钮经当前来牌校验为胡", "offer_source": offer_source}
        return _wait("tang按钮未通过胡牌校验，等待下一帧确认")

    # ---- 0. 强制胡牌优先（最高优先级，先于一切分支）----
    # 只要客户端给了 hu 选项，就绝不允许返回 guo/pass。
    # 这条是硬约束：32 倍龙七对被自己打出去的教训。
    if "hu" in merged or "zimo" in merged or "hu" in avail or "zimo" in avail:
        if "zimo" in merged and _hu_suits_ok(hand, state) and E.is_hu(hand, meld_k):
            return {"action_type": "zimo", "decider": "local", "reason": "自摸可胡"}
        r = decide_response(hand, meld_k, ["hu"], state, ptile, offer_source, request=body)
        if r.get("action_type") == "hu":
            return r
        # 14 张完整牌型直接自摸
        if selfdraw_allowed and len(hand) % 3 == 2:
            try:
                if _hu_suits_ok(hand, state) and E.is_hu(hand, meld_k):
                    return {"action_type": "zimo", "decider": "local",
                            "reason": "自摸可胡(强制)"}
            except Exception:
                pass

    # ---- 1. 定缺阶段 ----
    if "dingque" in avail or "dingque" in pending or any(a.startswith("dingque") for a in avail):
        opening_model=(rl_context or {}).get('model') or {}
        if opening_model.get('opening_profile') in ('public_clear_search_v1','public_rollout_search_v1'):
            raw_hand=state.get('hand')
            if (not isinstance(raw_hand,list) or len(raw_hand)!=len(hand)
                    or len(hand) not in (13,14) or meld_k!=0):
                return _wait('定缺快照不完整，等待合法13或14张无副露手牌')
            from training.opening_search import choose_lack,choose_lack_rollout
            try:
                if opening_model['opening_profile']=='public_rollout_search_v1':
                    search=choose_lack_rollout(hand,state,opening_model.get('opening_samples',32),opening_model.get('opening_draws',8))
                else:search=choose_lack(hand,state,opening_model.get('opening_samples',48))
            except ValueError:
                return _wait('定缺手牌未通过完整性校验，等待新快照')
            suit=search['suit']
            return {'action_type':('dingquewan','dingquetong','dingquetiao')[suit],
                'suit':suit,'decider':'local','dingque_search':search,
                'reason':'比较清缺所需回合与清缺后进度，优先更快听牌'}
        return decide_dingque(hand, state)

    # ---- 2. 换三张 ----
    if "huanpai" in avail or "huanpai" in pending:
        return decide_huanpai(hand, state)

    # ---- 3. 有响应动作（碰/杠/胡/过）就优先响应 ----
    if merged & {"peng", "gang", "hu", "chi"}:
        act = decide_response(hand, meld_k, sorted(merged), state, ptile, offer_source, request=body)
        call_model=(rl_context or {}).get('model') or {}
        if (act and act.get('action_type')=='guo' and 'peng' in merged
                and call_model.get('call_profile')=='ready_speed_v1'):
            alternative=_ready_call_choice(hand,meld_k,sorted(merged),ptile,state,offer_source,call_model)
            if alternative:
                act=alternative
                rl_context['status'].update(used=True,state='active',
                    message='RL：按提速策略碰后听牌，并预检弃牌风险。')
                if (rl_context or {}).get('_stats') is not None:
                    stats=rl_context['_stats'];stats['ready_call_changed']=stats.get('ready_call_changed',0)+1
        if act:
            act["offer_source"] = offer_source
        if act and (act.get("action_type") != "guo" or "discard" not in avail):
            return act

    # ---- 4. 自己回合：能胡先胡，再看打哪张 ----
    if is_turn or "discard" in avail:
        if state.get("is_my_turn") is False:
            return _wait("协议尚未轮到本家，等待摸牌或碰牌确认")
        # 自摸：手牌已是完整牌型（3n+2）且能胡
        if selfdraw_allowed and len(hand) % 3 == 2:
            try:
                if _hu_suits_ok(hand, state) and E.is_hu(hand, meld_k):
                    return {"action_type": "zimo", "decider": "local",
                            "reason": "自摸可胡"}
            except Exception:
                pass
        return decide_discard(hand, meld_k, state, avail, rl_context=rl_context, request=body)

    # Only an explicit pass menu authorizes clicking the pass button.
    if merged & {"guo", "pass"}:
        return {"action_type": "guo", "decider": "local"}
    return _wait("当前没有可执行动作，等待下一帧")


def _suit_profile(hand):
    """分析三门的结构质量。

    返回 {suit: {"n":张数, "pairs":对子数, "trips":刻子数,
                 "quads":杠数, "runs":顺子数, "partial":搭子数,
                 "iso":孤张数, "score":结构分}}
    """
    out = {}
    for s in (0, 1, 2):
        tiles = sorted(c for c in hand if c // 9 == s)
        n = len(tiles)
        hist = {}
        for c in tiles:
            hist[c] = hist.get(c, 0) + 1

        quads = sum(1 for v in hist.values() if v >= 4)
        trips = sum(1 for v in hist.values() if v == 3)
        pairs = sum(1 for v in hist.values() if v == 2)

        # 顺子与搭子：用剩余的单张判断
        single = sorted(c for c, v in hist.items() if v == 1)
        runs = 0
        partial = 0
        used = set()
        ss = list(single)
        # 找完整顺子
        for c in ss:
            if c in used:
                continue
            if c + 1 in ss and c + 2 in ss and c + 1 not in used and c + 2 not in used:
                runs += 1
                used.update((c, c + 1, c + 2))
        # 找搭子（相邻或隔一张）
        rest = [c for c in ss if c not in used]
        for c in rest:
            if c in used:
                continue
            if c + 1 in rest and c + 1 not in used:
                partial += 1
                used.update((c, c + 1))
            elif c + 2 in rest and c + 2 not in used:
                partial += 1
                used.update((c, c + 2))
        iso = len([c for c in rest if c not in used])

        # 结构分：完整面子最值钱，搭子次之，孤张最差
        score = (quads * 4.0 + trips * 3.0 + pairs * 2.0
                 + runs * 2.5 + partial * 1.0 + iso * (-0.8))

        out[s] = {"n": n, "pairs": pairs, "trips": trips, "quads": quads,
                  "runs": runs, "partial": partial, "iso": iso,
                  "score": score}
    return out


def _dingque_map(state):
    """读各家定缺。返回 {seat: 0/1/2}，缺未知的不含在内。

    客户端字段：dingque_suits = {"0": 2, "1": 1, "2": 2, "3": 0}
    值是花色索引 0=万 1=筒 2=条
    """
    out = {}
    ds = state.get("dingque_suits")
    if isinstance(ds, dict):
        for k, v in ds.items():
            try:
                seat = int(k)
            except (TypeError, ValueError):
                continue
            if isinstance(v, int) and 0 <= v <= 2:
                out[seat] = v
    # 单家定缺兜底
    my = state.get("my_index")
    dq = state.get("dingque_suit")
    if isinstance(my, int) and isinstance(dq, int) and 0 <= dq <= 2:
        out.setdefault(my, dq)
    return out


def _flush_availability(suit, state, my_index):
    """目标花色 suit 的『可得性』系数 0.55 ~ 1.35

    原理（血战到底 + 定缺）：定缺决定每家不要哪一门，那门牌会被尽快打出。
    我要做的花色 S，能得到它的两条途径：
      A. 自摸牌墙
      B. 别人打出 → 我碰/杠（川麻不能吃）

    对手定缺 = d 时的三种情况：
      1) d == S  （对手也缺 S）
         → 他们手里不留 S，会立刻打出。但他们也不会「囤」S 给我碰。
         → 牌墙里的 S 会因为三家都打而快速消耗到牌河
         → 净效果：略不利（我摸不到，只能靠他们打出来碰，机会一次性）
      2) d != S 且 d != 我缺的那门
         → 对手留 S，S 被扣在手里，我摸不到
         → 明显不利
      3) d == 我缺的那门
         → 对手也不留我缺的那门，但他们留 S
         → 中性偏不利

    最理想的局面其实是：**只有我一家做 S，且牌墙还厚**（早巡）。
    所以这里只做「对手拦截度」修正，不做过度的正向加成。
    """
    dq = _dingque_map(state)
    if not dq:
        return 1.0      # 不知道就中性

    others = [(s, d) for s, d in dq.items() if s != my_index]
    if not others:
        return 1.0

    my_dq = dq.get(my_index)

    n_also_missing = sum(1 for _, d in others if d == suit)      # 对手也缺这门
    n_holding = sum(1 for _, d in others if d != suit)           # 对手留着这门
    total = len(others)

    score = 1.0

    # 对手留着这门 → 牌被扣住，我摸不到
    score -= n_holding * 0.18

    # 对手也缺这门 → 他们会打出来（可以碰），但牌墙里没有
    # 净效果略正（能碰），但比"对手留着"好
    score += n_also_missing * 0.12

    # 三家都缺这门：他们都会尽快打出，牌河里全是这门
    # 我虽然能碰，但碰完要自己摸剩下的 —— 中等，不算最好
    if total >= 2 and n_also_missing == total:
        score -= 0.05

    # 三家都不缺：全被扣死，最差
    if n_holding == total:
        score -= 0.20

    return max(0.55, min(1.35, score))


def _flush_potential(prof, state=None, my_index=None):
    """清一色潜力：某门张数 >= 9 且结构不差，就值得刻意做清一色。

    加入「对手定缺」影响：
        目标花色的可得性 × 系数，决定这个清一色值不值得做。

    返回 (suit, 强度 0~1) 或 (None, 0)
    """
    if prof is None:
        return None, 0.0
    known_meld_suits = {tile_code(t) // 9 for m in (state or {}).get('melds') or []
                        for t in m.get('tiles') or [] if tile_code(t) is not None}
    best_s, best_v = None, 0.0
    for s, p in prof.items():
        if known_meld_suits - {s}:
            continue
        if p["n"] < 9:
            continue
        # 基础：张数越多、结构越好，越值得做
        ratio = p["n"] / 14.0
        struct = max(0.0, min(1.0, p["score"] / 10.0))
        v = ratio * 0.6 + struct * 0.4
        if p["n"] >= 12:
            v += 0.25          # 12 张以上基本就是清一色了
        elif p["n"] >= 10:
            v += 0.10

        # 对手定缺修正
        if state is not None and isinstance(my_index, int):
            avail = _flush_availability(s, state, my_index)
            # avail 0.6~1.6 → 系数 0.75~1.25
            v *= (0.75 + (avail - 0.6) / 1.0 * 0.5)

        if v > best_v:
            best_s, best_v = s, v
    return best_s, min(1.0, best_v)


def _flush_profile(hand, state):
    import route as R
    material = R.flush_material(hand, state)
    return _suit_profile(material['codes']) if material is not None else None


def decide_dingque(hand, state=None):
    """定缺：既要丢废门，也要保住清一色的可能。

    判定顺序：
      1. 如果某门 12 张以上 → 缺另外两门里更差的那门（保住清一色）
      2. 否则按「张数 + 结构」打分，缺分最低的一门
    """
    prof = _suit_profile(hand)
    mi = state.get("my_index") if isinstance(state, dict) else None
    flush_suit, flush_v = _flush_potential(prof, state, mi)

    # 已经有清一色雏形：绝不能缺这门
    if flush_suit is not None and flush_v >= 0.55:
        others = [s for s in (0, 1, 2) if s != flush_suit]
        # 缺另外两门里更差的那门
        pick = min(others, key=lambda s: (prof[s]["n"], prof[s]["score"]))
        name = {0: "dingquewan", 1: "dingquetong", 2: "dingquetiao"}[pick]
        return {"action_type": name, "decider": "local", "suit": pick,
                "reason": "保清一色(%d张%s)" % (prof[flush_suit]["n"],
                                              ("万", "筒", "条")[flush_suit])}

    # 常规：张数 + 结构分最低的一门最该缺
    best_suit, best_score = None, None
    for s in (0, 1, 2):
        p = prof[s]
        score = p["n"] * 1.0 + p["score"]
        if best_score is None or score < best_score:
            best_score, best_suit = score, s

    suit_idx = best_suit
    name = {0: "dingquewan", 1: "dingquetong", 2: "dingquetiao"}[suit_idx]
    return {"action_type": name, "decider": "local", "suit": suit_idx}


def _pick_exchange(hand, suit):
    return list(_exchange_choice(tuple(sorted(hand)), suit))


@lru_cache(maxsize=512)
def _exchange_choice(hand, suit):
    """Compare complete three-tile choices, not ranks of individual singles.

    The remainder is a partial hand awaiting three unknown incoming tiles. Its
    structural shanten and improving draws rank what we KEEP; they do not predict
    the final exchanged hand or its win rate. Original tiles stay unavailable.
    """
    pool = sorted(c for c in hand if c // 9 == suit)
    visible = {c: hand.count(c) for c in set(hand)}
    candidates = []
    for combo in sorted(set(combinations(pool, 3))):
        rest = list(hand)
        for c in combo:
            rest.remove(c)
        structure = E.xiangting(rest, 0)
        candidates.append((structure, combo, rest))
    if not candidates:
        return ()
    best_structure = min(item[0] for item in candidates)
    ranked = []
    for structure, combo, rest in candidates:
        if structure != best_structure:
            continue
        improving = E.ukeire(rest, 0, visible=visible)
        before_pairs = sum(hand.count(c)//2 for c in set(hand))
        kept_pairs = sum(rest.count(c)//2 for c in set(rest))
        split_pairs = sum(hand.count(c)>=2 and rest.count(c)==1 for c in set(hand))
        # Only a tie-break: preserve central tiles with more sequence connections.
        centrality = sum(min(c % 9, 8 - c % 9) for c in rest)
        ranked.append(((split_pairs, before_pairs-kept_pairs, -improving, -centrality, combo), combo))
    return min(ranked)[1]


def decide_huanpai(hand, state=None):
    """换三张：必须同花色 3 张。

    核心原则：
      1. 有清一色雏形（某门 >= 9 张且结构评分支持）→ 优先换出其它门
      2. 没有雏形 → 按张数与结构选择较弱花色，再比较三张组合的保留结构
      3. 面子/搭子完整性和改良能力优先，同等结构优先保留中张
    """
    prof = _suit_profile(hand)
    if len(hand) not in (13, 14):
        return _wait("换三张手牌尚未完整，等待13或14张快照")

    def response(suit, reason):
        picked = _pick_exchange(hand, suit)
        if len(picked) != 3:
            return _wait("当前花色不足三张，等待完整换牌状态")
        kept = list(c for c in hand if c // 9 == suit)
        for c in picked:
            kept.remove(c)
        rest = list(hand)
        for c in picked:rest.remove(c)
        pairs = {'kept_pairs':sum(rest.count(c)//2 for c in set(rest)),
                 'split_pairs':sum(hand.count(c)>=2 and rest.count(c)==1 for c in set(hand)),
                 'whole_pairs_sent':sum(picked.count(c)>=2 and c not in rest for c in set(picked))}
        return {"action_type": "huanpai", "decider": "local",
                "huanpai_tiles": [label_of(c) for c in picked],
                "tile_label": label_of(picked[0]),
                "reason": reason + "；比较整组三张，优先保留面子和好搭子",
                "exchange_kept": [label_of(c) for c in kept], "exchange_pairs":pairs}

    mi = state.get("my_index") if isinstance(state, dict) else None
    flush_suit, flush_v = _flush_potential(prof, state, mi)

    # ---- 1. 保清一色：从非大花色里挑 ----
    if flush_suit is not None and flush_v >= 0.55:
        # 候选池 = 其它两门，按「张数多→少、结构差→好」排
        cand_suits = sorted([s for s in (0, 1, 2) if s != flush_suit],
                            key=lambda s: (-prof[s]["n"], prof[s]["score"]))
        for s in cand_suits:
            if prof[s]["n"] >= 3:
                return response(s, "保清一色(%s %d张)" % (
                    ("万", "筒", "条")[flush_suit], prof[flush_suit]["n"]))
        # 其它门都不够 3 张：只能从大花色内比较所有合法组合。
        return response(flush_suit, "其他门不足3张，从大花色比较保留结构")

    # ---- 2. 常规：与定缺一致，同时比较留牌价值和清缺负担 ----
    # 仅按结构分会忽略长门剩下的张数，甚至拆长门对子却留下短弱门。
    # 结构分仍保留顺子/刻子/对子价值，不是无条件换张数最少的一门。
    order = sorted((0, 1, 2), key=lambda s: (prof[s]["score"] + prof[s]["n"], prof[s]["n"]))
    eligible = [s for s in order if prof[s]["n"] >= 3]
    if eligible:
        pick = eligible[0]
        previous = min(eligible, key=lambda s: (prof[s]["score"], prof[s]["n"], s))
        protected = False
        if pick != previous:
            def remaining(suit):
                rest = list(hand)
                for tile in _pick_exchange(hand, suit):
                    rest.remove(tile)
                return rest

            old_rest, new_rest = remaining(previous), remaining(pick)
            if len({c // 9 for c in new_rest}) <= 2:
                # A three-suit partial hand can look closer only by using the
                # suit it must later clear. Compare legal two-suit projections
                # when this exchange itself clears a suit; incoming tiles stay
                # unknown, so this is a structure guard, never a win forecast.
                old_structure = min(E.xiangting([c for c in old_rest if c // 9 != s], 0)
                                    for s in (0, 1, 2))
            else:
                old_structure = E.xiangting(old_rest, 0)
            if E.xiangting(new_rest, 0) > old_structure:
                pick, protected = previous, True
        reason = "按张数与结构换较弱门(%s)" % ("万", "筒", "条")[pick]
        reason += "；保留结构保护" if protected else "；兼顾清缺与保留结构"
        return response(pick, reason)

    return _wait("没有同花色三张，不发送非法换牌")


def _hu_without_tile(hand, meld_k):
    """没给 pending_tile 时，反推「能胡的是哪张」。

    客户端发 hu 询问但 pending_tile 为空（实测多次出现），
    此时用穷举：13 张手牌 + 任意一张 34 种牌，能组成完整牌型就说明确实听牌。
    返回可胡的牌码（取第一个），没有则 None。
    """
    if len(hand) % 3 != 1:          # 只有 13/10/7/4 张才需要补一张
        return None
    have = {}
    for c in hand:
        have[c] = have.get(c, 0) + 1
    for c in range(27):
        if have.get(c, 0) >= 4:     # 四张都在自己手里，不可能再来
            continue
        try:
            if E.is_hu(list(hand) + [c], meld_k):
                return c
        except Exception:
            continue
    return None


def _hu_hand(hand, meld_k, ptile):
    """不管客户端给的是 13 张还是 14 张，都能正确判胡。

    客户端行为（实测）：
      他家出牌时，三种情况都出现过——
        A. hand 13 张（不含那张）   -> 需要 hand + ptile
        B. hand 14 张（已含那张）   -> 直接判 hand
      所以按张数自适应，两种都试，任一成立即胡。
    """
    cands = []
    if len(hand) % 3 == 2:          # 14/11/8/5：已是完整牌型，直接判
        cands.append(list(hand))
    if ptile is not None:
        h = list(hand) + [ptile]
        if len(h) % 3 == 2:
            cands.append(h)
        # 也试「已含那张」的减牌版本（14 张重复计入的情况）
        if ptile in hand:
            h2 = list(hand)
            h2.remove(ptile)
            if len(h2) % 3 == 2:
                cands.append(h2)     # 13 张版本，再配 ptile 就是上面那个
    for c in cands:
        try:
            if E.is_hu(c, meld_k):
                return True
        except Exception:
            continue
    # 兜底：13 张且没给牌时，反推是否处于听牌
    if ptile is None and _hu_without_tile(hand, meld_k) is not None:
        return True
    return False


def _lack_left(hand, state):
    """手里还剩几张定缺门的牌。>0 说明缺门没清完。

    规则要求：定缺那门必须先打完，否则流局查花猪赔满贯。
    缺门不能组成合法胡牌。碰牌需要比较即时清缺及两门结构，
    杠牌按独立的补牌/退税门控判断。
    """
    dq = dingque_of(state)
    if not dq:
        return 0
    return sum(1 for c in hand if ("万", "筒", "条")[c // 9] == dq)


def _gang_progress_margin(before, after, visible, kind, state, threat, risk):
    """Cheap public-inventory proxy, not wall odds or room settlement value.

    Reuse the fully evaluated live outs: an extra replacement draw can offset
    some lost flexibility, but not a large loss over the next few own draws.
    The short window holds today's shape fixed; it is not a rollout win rate.
    No extra shanten search, sampling, hidden wall or opponent hand is needed.
    """
    unknown = sum(max(0, 4 - visible.get(c, 0)) for c in range(27))
    if not unknown:
        return None
    won = set()
    for item in state.get('won_players') or []:
        seat = item.get('seat', item.get('index')) if isinstance(item, dict) else item
        if isinstance(seat, int) and seat in range(4):
            won.add(seat)
    # A partial present_seats list is not evidence that the other seats left.
    opponents = len(set(range(4)) - won - {state.get('my_index', 0)})
    remain = state.get('remaining_tiles')
    remain = remain if isinstance(remain, int) else 40
    draws = min(3, max(1, remain // max(1, opponents + 1)))
    replacement = after['ukeire'] / unknown
    loss = draws * (before['ukeire'] - after['ukeire']) / unknown
    pressure = max(0.0, min(1.0, threat))
    # Bounded heuristic credits only: these are NOT certified payment units.
    # Concealed/added kongs can involve several active payers, exposed one one.
    payers = min(1, opponents) if kind == 'ming' else opponents
    credit = min(.12, .02 * payers * (2 if kind == 'an' else 1)) * (1 - pressure)
    robbery = .2 * max(0.0, min(1.0, risk)) * pressure if kind == 'bu' else 0.0
    return replacement - loss + credit - robbery, replacement, loss, credit, robbery


def _kong_replacement_outs(hand, meld_k, state, visible, deadline):
    """Enumerate the actual replacement draw, counting public unseen copies.

    A draw can win immediately or allow a legal discard with a live wait.
    The two counts are disjoint. A timeout invalidates the entire calculation.
    """
    if len(hand) + 3 * meld_k != 13:
        return None
    wins = ready = 0
    for draw in range(27):
        if monotonic() >= deadline:
            return None
        copies = max(0, 4 - visible.get(draw, 0))
        if not copies:
            continue
        drawn = list(hand) + [draw]
        if E.is_hu(drawn, meld_k) and V.legal_suits(drawn, state):
            wins += copies
            continue
        if E.xiangting(drawn, meld_k) != 0:
            continue
        after_visible = dict(visible)
        after_visible[draw] = after_visible.get(draw, 0) + 1
        lack = state.get('dingque_suit')
        forced = {c for c in drawn if c // 9 == lack}
        for discard, waits in E.waits_by_discard(drawn, meld_k).items():
            if discard not in (forced or set(drawn)):
                continue
            rest = list(drawn); rest.remove(discard)
            if any(after_visible.get(wait, 0) < 4 and V.legal_suits(rest + [wait], state)
                   for wait in waits):
                ready += copies
                break
    if monotonic() >= deadline:
        return None
    return wins, ready


def _kong_known_physical_counts(hand, state, tile, kind):
    """Count public physical tiles before clipping, respecting river mirrors."""
    from collections import Counter
    counts = Counter(hand)
    me = state.get('my_index')
    groups = [(me, meld) for meld in state.get('melds') or []]
    for seat, melds in (state.get('opponent_melds') or {}).items():
        if str(seat) != str(me):
            groups.extend((seat, meld) for meld in melds or [])
    river = state.get('river')
    has_river = isinstance(river, list)
    discards = state.get('discards') or {}
    if has_river:
        counts.update(c for t in river if (c := tile_code(t)) is not None)
    else:
        for values in discards.values():
            counts.update(c for t in values or [] if (c := tile_code(t)) is not None)
    for seat, meld in groups:
        if not isinstance(meld, dict):
            return None
        codes = [tile_code(item) for item in meld.get('tiles') or []]
        if len(codes) not in (3, 4) or None in codes:
            return None
        # Without a live river, the history still contains a claimed tile.
        # Remove it once before adding the full public meld.
        if not has_river:
            source = meld.get('from_who')
            source_discards = discards.get(str(source), discards.get(source, [])) or []
            if (source is not None and str(source) != str(seat)
                    and any(tile_code(t) == codes[0] for t in source_discards)):
                counts[codes[0]] = max(0, counts[codes[0]] - 1)
        counts.update(codes)
    if kind == 'ming':
        if has_river:
            current_is_counted = bool(river) and tile_code(river[-1]) == tile
        else:
            # Historical per-seat arrays have no cross-seat ordering; a
            # matching last opposing discard may already be the offered tile.
            current_is_counted = any(str(seat) != str(me) and values
                and tile_code(values[-1]) == tile for seat, values in discards.items())
        if not current_is_counted:
            counts[tile] += 1
    return counts


def _gang_value_ok(hand, meld_k, tile, kind, state):
    """Compare legal live progress/value before and after a kong plus public risk.

    The returned reason is a contextual heuristic, not a promised kong profit.
    Post-kong evaluation is before the unknown supplementary draw.
    """
    remain = state.get("remaining_tiles")
    if not isinstance(remain, int):
        remain = 40

    # 缺门牌不能固定进副露；手里的缺门牌仍可在补摸后打出。
    dq = dingque_of(state)
    lack = ("万", "筒", "条").index(dq) if dq else None
    if tile // 9 == lack:
        return False, "缺门%s不杠，直接打" % dq

    # 明杠移走3张、暗杠4张；补杠只移走新增1张，不增加副露组数。
    take = 4 if kind == "an" else 1 if kind == "bu" else 3
    expected = 13 if kind == 'ming' else 14
    if kind not in ('an', 'bu', 'ming') or len(hand) + 3 * meld_k != expected:
        return False, "杠牌阶段或张数不匹配"
    if hand.count(tile) < take or (kind == "bu" and tile not in _pung_codes(state)):
        return False, "杠牌数量或已有碰牌不匹配"

    physical = _kong_known_physical_counts(hand, state, tile, kind)
    if physical is None:
        return False, "副露信息不完整，暂不杠"
    if any(count > 4 for count in physical.values()):
        return False, "手牌与副露同种牌超过4张，等待状态同步，不杠"

    if remain <= 0:
        return False, "牌墙已尽，没有补牌机会，不杠"
    base_state = dict(state, hand=[V.tile(c) for c in hand])
    vis = V.inventory(hand, base_state)
    if kind == 'ming':
        vis[tile] = min(4, max(vis.get(tile, 0), hand.count(tile) + 1))
    before = V.best_summary(hand, meld_k, base_state, vis)
    if (len(hand) + 3 * meld_k == 14 and before['shanten'] == 0
            and before['ukeire'] == 0):
        # A theoretical ready hand with every wait already visible is dead.
        # Compare against the best legal, live alternative, matching the
        # discard selector's existing dead-wait handling.
        viable = [option for option in V.discard_options(hand, meld_k, base_state, vis)
                  if option['ukeire'] > 0]
        if viable:
            before = min(viable, key=lambda option: (
                option['shanten'], -option['wait_value'], -option['ukeire']))
    try:
        after, next_k, next_state = V.kong_state(hand, meld_k, tile, kind, base_state)
    except (ValueError, TypeError):
        return False, "杠牌状态不完整，等待确认"
    non_lack_tiles = [c for c in after if c // 9 != lack]
    if not V.legal_suits(non_lack_tiles, next_state):
        return False, "杠后花色或定缺不合法，不杠"
    result = V.summary(after, next_k, next_state)

    import defense as D
    seat = state.get('my_index', 0)
    threat = D.threat_level(state, seat)
    risk = D.danger_table(state, seat, candidates=[tile]).get(tile, 0.0)
    if kind == 'bu' and threat >= .6 and risk >= .55:
        return False, "对手威胁较高，补杠有抢杠风险，暂不补杠"
    seven = Q.profile(hand, meld_k, base_state)
    if seven['near'] and seven['shanten'] <= before['shanten']:
        return False, "保留活七对/龙七对路线，开杠会失去资格"
    if result['shanten'] == 0 and not result['waits']:
        return False, "杠后理论听牌但没有合法活听口，不杠"
    if result['shanten'] > before['shanten']:
        replacement = _kong_replacement_outs(after, next_k, next_state, vis, monotonic() + .6)
        detail = ("；补摸直接胡%d张、恢复活听%d张（公开未见不等于牌墙）" % replacement
                  if replacement is not None else "；补摸分析未完整算出")
        return False, "杠后补摸前向听%d→%d%s，暂不杠" % (before['shanten'], result['shanten'], detail)
    if before['shanten'] == 0:
        if (result['ukeire'] < before['ukeire'] * .75
                and result['wait_value'] <= before['wait_value']):
            return False, "杠后活听张%d→%d且牌型价值未提高，不杠" % (before['ukeire'], result['ukeire'])
    if remain <= 12 and result['shanten'] > 0:
        return False, "只剩%d张且杠后仍未听，补牌和退税风险较高，不杠" % remain
    if threat >= .75 and result['shanten'] > 0:
        return False, "对手威胁较高且本家未听，不扩大杠牌风险"
    if result['ukeire'] <= 0:
        return False, "杠后没有可见库存支持的有效进张，不杠"
    if (before['shanten'] > 0 and result['shanten'] == before['shanten']
            and result['ukeire'] < before['ukeire']):
        comparison = _gang_progress_margin(before, result, vis, kind, state, threat, risk)
        if comparison is not None and comparison[0] < -.1:
            _, replacement, loss, credit, robbery = comparison
            return False, (
                "未听牌杠后活进张%d→%d；公开进度启发：补牌%.2f，结构损失%.2f，"
                "杠分权重%.2f，抢杠扣分%.2f，不杠" %
                (before['ukeire'], result['ukeire'], replacement, loss, credit, robbery))
    return True, "比较不杠/杠后：向听%d→%d，活进张%d→%d；余牌%d，对手威胁%.2f" % (
        before['shanten'], result['shanten'], before['ukeire'], result['ukeire'], remain, threat)


def _compare_ming_responses(hand,meld_k,pending,state,tile,why,offer_source,request=None):
    """Compare certified live-ready alternatives; include the kong replacement.

    A frozen public-unseen model is not a net score/settlement calculator.
    Unready alternatives remain under the existing contextual kong checks.
    """
    import defense as D
    base={'action_type':'gang','tile_label':label_of(tile),'gang_kind':'ming','decider':'local','reason':why}
    if (request or {}).get('use_rl'):return base
    visible=visible_counts(state);visible[tile]=min(4,max(visible.get(tile,0),hand.count(tile)+1))
    after,k,ks=V.kong_state(hand,meld_k,tile,'ming',state)
    kong=V.summary(after,k,ks,visible)
    if kong['shanten']!=0 or not kong['waits']:return base
    pool=sum(max(0,4-visible.get(c,0)) for c in range(27))
    horizon=S.own_draw_horizon(state,cap=4)
    if pool<5 or horizon<1:return base
    windows=sorted({min(3,horizon),min(4,horizon)})
    opponents=len(D.alive_opponents(state,state.get('my_index',0)))
    remain=state.get('remaining_tiles')
    future=max(0,(remain-1)//(opponents+1)) if type(remain) is int else horizon
    kong_draws={str(h):1+min(h,future) for h in windows}
    def view(v,draws):
        return {'live_outs':v['ukeire'],'fan_values':sorted({w['fan'] for w in v['waits'].values()}),
                'waits':{label_of(c):w['count'] for c,w in v['waits'].items()},
                'draws':draws,'scores':{str(h):S.ready_value(v,pool,draws[str(h)]) for h in windows}}
    meta={'chosen':'gang','kong':view(kong,kong_draws),'windows':windows,
          'basis':'合法活听基础番值与均匀公开未见库存窗口，补摸及补摸胡额外加倍上界计入并按已知房规封顶；未合并杠分、退税或对手先胡，非净收益'}
    # Be conservative about refusing a kong: count the additional x2 for a
    # replacement-draw win as an upper-bound benefit, respecting the known cap.
    limit=V.room_limit(state)
    cap=(limit['multiplier_cap']/2 if limit and limit['zimo_mode']=='add_fan' else float('inf'))
    supplement_bonus=sum(w['count']*(min(w['fan']*2,cap)-min(w['fan'],cap)) for w in kong['waits'].values())/pool
    meta['kong']['supplement_win_bonus_bound']=supplement_bonus
    for h in windows:meta['kong']['scores'][str(h)]+=supplement_bonus
    own_draws={str(h):h for h in windows}
    before=V.summary(hand,meld_k,state,visible)
    if before['shanten']==0:meta['pass']=view(before,own_draws)
    approved=_try_peng(hand,meld_k,pending,tile,state,offer_source)
    options=[]
    if approved and approved.get('action_type')=='peng':
        ph,ps=V.pung_state(hand,tile,state)
        # Use the actual deterministic post-call policy, including its risk
        # choice and current manual target. Never score an invented discard
        # that the next decision would immediately reject.
        from copy import deepcopy
        preview_body=deepcopy(request or {})
        ps.update(is_my_turn=True,has_drawn=False,drawn_tile=None,pending_tile=None,last_tile=None)
        for key in ('pending_actions','pending','actions'):ps[key]=[]
        preview_body.update(state=ps,available=['discard'],use_rl=False,use_mabao=False,diagnostic=True)
        preview=decide_state(preview_body)
        preview_code=MS._label_code(preview.get('tile_label')) if preview.get('action_type')=='discard' else None
        for option in V.discard_options(ph,meld_k+1,ps,visible):
            if option['tile']!=preview_code:continue
            if option['shanten']!=0 or not option['waits']:continue
            p=view(option,own_draws);p['planned_discard']=label_of(option['tile'])
            p['discard_risk']=D.danger_table(state,state.get('my_index',0),[option['tile']]).get(option['tile'],1.)
            if (p['discard_risk']>.55 or D.threat_level(state,state.get('my_index',0))>=.75):continue
            dominates=all(p['scores'][str(h)]+1e-9>=meta['kong']['scores'][str(h)] for h in windows)
            strict=any(p['scores'][str(h)]>meta['kong']['scores'][str(h)]+1e-9 for h in windows)
            # Preserve the base fan as well as live width. A currently legal
            # better ready route must not be traded away to manufacture a call.
            if before['shanten']==0:
                dominates &= all(p['scores'][str(h)]+1e-9>=meta['pass']['scores'][str(h)] for h in windows)
            mean=option['wait_value']/option['ukeire'];gmean=kong['wait_value']/kong['ukeire']
            if dominates and strict and mean+1e-9>=gmean:options.append(p)
    if options:
        p=max(options,key=lambda x:(x['scores'][str(max(windows))],-x['discard_risk']))
        meta.update(chosen='peng',pung=p)
        reason='明杠/碰/过比较：碰后打%s，保留同等或更高基础番值，活听%d张优于杠后%d张；已计入杠的补摸机会' % (p['planned_discard'],p['live_outs'],kong['ukeire'])
        return {'action_type':'peng','tile_label':label_of(tile),'offer_source':offer_source,
                'decider':'local','reason':reason,'analysis':{'ming_call_comparison':meta}}
    if 'pass' in meta and set(pending)&{'guo','pass'}:
        p=meta['pass'];g=meta['kong']
        if all(p['scores'][str(h)]+1e-9>=g['scores'][str(h)] for h in windows) and any(p['scores'][str(h)]>g['scores'][str(h)]+1e-9 for h in windows):
            meta['chosen']='guo'
            return {'action_type':'guo','decider':'local','reason':'明杠/碰/过比较：保留当前活听在比较窗口中更优，暂不明杠',
                    'analysis':{'ming_call_comparison':meta}}
    base['analysis']={'ming_call_comparison':meta}
    return base


def decide_response(hand, meld_k, pending, state, ptile=None, offer_source=None, request=None):
    """他家出牌后的响应：胡优先，明杠需与碰后弃牌、过牌比较。

    ptile 由调用方算好传入；没有就当场从 state 兜底取一张。
    """
    if ptile is None:
        ptile = tile_to_engine(
            state.get("pending_tile") or state.get("last_tile") or {})

    extra = ptile if len(hand) % 3 == 1 else None
    if ptile is None and len(hand) + 3 * meld_k == 13:
        return _wait("缺少待响应牌，等待完整状态；不自动点过")
    can_hu = _hu_suits_ok(hand, state, extra) and _hu_hand(hand, meld_k, ptile)
    if "hu" in pending and can_hu:
        return {"action_type": "hu", "tile_label": label_of(ptile) if ptile is not None else "",
                "decider": "local", "reason": "当前可合法胡牌；收益与追清代价见分析"}

    own_turn = (bool(state['is_my_turn']) if 'is_my_turn' in state
                else ptile is None and len(hand) + 3 * meld_k == 14)
    if "gang" in pending and own_turn:
        candidates = [(c, "an") for c in sorted(set(hand)) if hand.count(c) == 4]
        candidates += [(c, "bu") for c in sorted(_pung_codes(state)) if hand.count(c) == 1]
        for c, kind in candidates:
            ok, why = _gang_value_ok(hand, meld_k, c, kind, state)
            if ok:
                return {"action_type": "gang", "tile_label": label_of(c), "gang_kind": kind,
                        "decider": "local", "reason": why}
        return {"action_type": "guo", "decider": "local", "reason": why if candidates else "无合适的暗杠或补杠"}

    if ptile is None:
        return _wait("缺少待响应牌，等待完整状态；不自动点过")
    # Some decoder snapshots include the opponent's offered tile in the hand.
    if not own_turn and len(hand) + 3 * meld_k == 14 and ptile in hand:
        hand = list(hand)
        hand.remove(ptile)
    if "gang" in pending and hand.count(ptile) == 3:
        ok, why = _gang_value_ok(hand, meld_k, ptile, "ming", state)
        if ok:
            return _compare_ming_responses(hand,meld_k,pending,state,ptile,why,offer_source,request)
    result = _try_peng(hand, meld_k, pending, ptile, state, offer_source)
    return result or {"action_type": "guo", "decider": "local"}


def _ready_call_choice(hand,meld_k,pending,ptile,state,offer_source,model):
    if ptile is None or state.get('is_my_turn') is True:return None
    normalized=hand[:]
    if len(normalized)+3*meld_k==14 and ptile in normalized:normalized.remove(ptile)
    if (len(normalized)+3*meld_k!=13 or _lack_left(normalized,state)
            or E.xiangting(normalized,meld_k)<=0):return None
    alternative=_try_peng(normalized,meld_k,pending,ptile,state,offer_source,prefer_ready=True)
    if not alternative or alternative.get('action_type')!='peng':return None
    future_hand,future_state=V.pung_state(normalized,ptile,state)
    future_state['is_my_turn']=True
    # Preview is deterministic and isolated: never add a hypothetical action
    # to an on-policy gradient trajectory or consume its sampling RNG.
    preview_context={'model':model,'status':{'requested':True,'used':False}}
    try:
        preview=decide_discard(future_hand,meld_k+1,future_state,['discard'],
            rl_context=preview_context,request={'state':future_state,'available':['discard']})
    except (ValueError,TypeError,KeyError,ArithmeticError):return None
    an=preview.get('analysis') or {};tile=preview.get('tile_label')
    risk=(an.get('danger') or {}).get(tile)
    if (preview.get('action_type')!='discard' or an.get('shanten')!=0
            or an.get('risk_estimator')=='fallback'
            or type(risk) not in (int,float) or not 0<=risk<=model.get('call_max_risk',.25)):
        return None
    alternative.update(ready_call_profile=True,post_call_preview={'tile':tile,'relative_risk':risk,'shanten':0})
    return alternative


def _pung_progress(hand, meld_k, state, visible):
    """Two-suit structure after clearing lack; not current ready or win odds.

    Forbidden tiles cannot contribute runs/pairs to the progress comparison.
    Their remaining count is reported separately; a projected ready shape
    cannot authorize a win while those tiles are still held.
    """
    lack = state.get('dingque_suit')
    kept = [c for c in hand if c // 9 != lack]
    if len(kept) == len(hand) and len(hand) + 3 * meld_k == 13:
        # Once the last lack tile is discarded, this is a real hand again.
        # A projected structural out must not bypass legal live-ready checks.
        value = V.summary(hand, meld_k, state, visible)
        return {'shanten': value['shanten'], 'ukeire': value['ukeire'], 'lack': 0}
    shanten = E.xiangting(kept, meld_k)
    outs = sum(max(0, 4 - visible.get(c, 0)) for c in range(27)
               if c // 9 != lack and visible.get(c, 0) < 4
               and E.xiangting(kept + [c], meld_k) < shanten)
    return {'shanten': shanten, 'ukeire': outs,
            'lack': sum(c // 9 == lack for c in hand)}


def _try_peng(hand, meld_k, pending, ptile, state, offer_source=None, prefer_ready=False):
    """碰的裁决：胡 > 不碰缺门 > 清缺进度和可用结构。

    川麻查花猪规则：流局时手上还有 3 种花色要赔满贯。
    所以缺门的对子绝不能碰——碰了就把缺门钉死在副露里，永远清不掉。
    碰其他门会得到一次即时弃牌机会，可用于打掉缺门，不能按缺门张数一刀切。
    """
    if "peng" not in pending or ptile is None or hand.count(ptile) < 2:
        return None

    dq = dingque_of(state)
    if dq and ("万", "筒", "条")[ptile // 9] == dq:
        return {"action_type": "guo", "decider": "local",
                "reason": "缺门%s不碰，碰了清不掉要查花猪" % dq}

    # A non-lack pung grants an immediate discard and can accelerate clearing.
    # Compare the usable two-suit shape, rather than counting forbidden runs
    # as useful progress or rejecting every hand with three lack tiles.
    nl = _lack_left(hand, state)
    before = E.xiangting(hand, meld_k)
    seven = Q.profile(hand, meld_k, state)
    after_hand, after_state = V.pung_state(hand, ptile, state)
    options = E.best_discards(after_hand, meld_k + 1)
    vis = visible_counts(state)
    # A tile recovered FROM the river is already counted there. An explicit
    # pending tile has no event id linking it to a same-valued historical tile:
    # conservatively include it unless it is already appended to the hand.
    snapshot_hand = hand_from_state(state)
    included_in_hand = (len(snapshot_hand) + 3 * meld_k == 14
                        and state.get("is_my_turn") is False
                        and snapshot_hand.count(ptile) == hand.count(ptile) + 1)
    if offer_source != "river+opponent_discard" and not included_in_hand:
        vis[ptile] = min(4, max(vis.get(ptile, 0), hand.count(ptile)) + 1)
    before_progress = _pung_progress(hand, meld_k, state, vis) if nl else None
    if before_progress:
        before = before_progress['shanten']
    # The best hypothetical non-lack discard is unavailable while clearing.
    options = [o for o in options if not nl or o['tile'] // 9 == state.get('dingque_suit')]
    progress_by_discard = {}
    if nl:
        for option in options:
            rest = list(after_hand); rest.remove(option['tile'])
            progress_by_discard[option['tile']] = _pung_progress(rest, meld_k + 1, after_state, vis)
    valid = []
    best_after = min((progress_by_discard[o['tile']]['shanten'] if nl else o['xiangting_after']
                      for o in options), default=99)
    for option in options:
        disc = option["tile"]
        if nl and dq != ("万", "筒", "条")[disc // 9]:
            continue
        remainder = after_hand.copy()
        remainder.remove(disc)
        progress = progress_by_discard.get(disc)
        xt = progress['shanten'] if progress else option["xiangting_after"]
        if xt > before or xt != best_after:
            continue
        live_waits = V.live_waits(remainder, meld_k + 1, after_state, vis)
        if xt == 0 and not _lack_left(remainder, after_state) and not live_waits:
            continue
        uk = progress['ukeire'] if progress else V.live_ukeire(remainder, meld_k + 1, after_state, vis)
        if uk > 0 or (progress and progress['lack'] > 0 and xt == 0):
            valid.append((xt, -uk, disc))
    if valid:
        after, minus_uk, discard = min(valid)
        if not nl and after == before and after > 0:
            before_uk = V.live_ukeire(hand, meld_k, state, vis)
            if -minus_uk <= before_uk:
                reason = '碰后向听未推进，改善进张%d→%d；保留原牌形' % (before_uk,-minus_uk)
                if meld_k == 0:reason+='及门清资格'
                return {'action_type':'guo','decider':'local','reason':reason,
                        'analysis':{'call_comparison':{'shanten_before':before,'shanten_after':after,
                        'outs_before':before_uk,'outs_after':-minus_uk,'planned_discard':label_of(discard),
                        'basis':'公开库存下的结构改善张数，不是胡牌概率；同向听无额外清缺收益时不为碰而碰'}}}
        if (nl and after == before and -minus_uk < before_progress['ukeire']):
            return {'action_type': 'guo', 'decider': 'local',
                    'reason': '碰后清缺虽快一张，但两门结构未推进且改善进张%d→%d，保留原牌形' %
                              (before_progress['ukeire'], -minus_uk)}
        remain = state.get('remaining_tiles')
        late_ready = isinstance(remain, int) and remain <= 12 and before > 0 and after == 0
        if (seven['near'] and seven['shanten'] <= before and not late_ready
                and not (prefer_ready and before>0 and after==0)):
            return {"action_type": "guo", "decider": "local", "reason": "保留活七对路线，碰牌会失去资格"}
        before_value = V.summary(hand, meld_k, state, vis)
        rest = list(after_hand); rest.remove(discard)
        after_value = V.summary(rest, meld_k + 1, after_state, vis)
        if not nl and before == 0 and after_value['wait_value'] < before_value['wait_value']:
            # P4 拒碰增强：已听牌时，若碰后能换宽听口（活听张数显著增加），
            # 即使番数/牌型价值略降也放行碰。R7 失血主因正是「听口窄却拒碰」：
            # 只见 4 张的窄听，碰后换宽听口能大幅提高胡出概率，价值下降可接受。
            before_outs = before_value.get('ukeire', 0)
            after_outs = after_value.get('ukeire', 0)
            widen = isinstance(before_outs, (int, float)) and isinstance(after_outs, (int, float)) \
                and after_outs >= before_outs + 2
            if not widen:
                return {'action_type': 'guo', 'decider': 'local', 'reason': '已听牌，碰后活听口牌型价值下降，保留原听牌'}
            # 换宽听口后仍需确认不因清缺/花色导致死听
            if after_value.get('waits') or after_outs > 0:
                return {'action_type': 'peng', 'tile_label': label_of(ptile), 'decider': 'local',
                        'reason': '已听但原听口窄（活听%d张），碰后换宽听口（%d张），胡出概率更高' %
                                  (before_outs, after_outs),
                        'analysis': {'call_comparison': {
                            'before_outs': before_outs, 'after_outs': after_outs,
                            'widened': True, 'planned_discard': label_of(discard),
                            'basis': '窄听换宽听：胡出概率优先于番数价值'}}}
        import defense as D
        if after >= before and after > 0 and ((isinstance(remain, int) and remain <= 12)
                or D.threat_level(state, state.get('my_index', 0)) >= .75):
            return {'action_type': 'guo', 'decider': 'local', 'reason': '终局或高威胁下碰牌未加快进度，暂不碰'}
        if nl:
            progress = progress_by_discard[discard]
            return {'action_type': 'peng', 'tile_label': label_of(ptile), 'decider': 'local',
                    'reason': '碰后可先打%s清缺：%d→%d张；清缺后结构向听%d→%d，改善牌%d张（非当前胡牌率）' %
                              (label_of(discard), nl, progress['lack'], before, after, -minus_uk),
                    'analysis': {'call_comparison': {
                        'lack_before': nl, 'lack_after_discard': progress['lack'],
                        'projected_shanten_before': before, 'projected_shanten_after': after,
                        'projected_outs_before': before_progress['ukeire'], 'projected_outs_after': -minus_uk,
                        'planned_discard': label_of(discard),
                        'discard_is_example': True,
                        'basis': '公开未见牌及清缺后两门结构；不是当前听牌或实际胡牌概率'}}}
        return {"action_type": "peng", "tile_label": label_of(ptile),
                "decider": "local", "reason": "碰后打%s：向听%d→%d，活进张%d" %
                (label_of(discard), before, after, -minus_uk)}
    return {"action_type": "guo", "decider": "local",
            "reason": "碰后无不退向听的活进张，避免死听"}


def _expected_multiplier(o, vis):
    """算一个已听牌候选的「期望倍底分」。

    ⚠ 关键：mj_engine.calc_fan 返回的 'fan' 字段实际是「倍数」不是「番数」，
    见 engine/mj_engine.py:596 注释「返回 {'fan': 倍数, ...}」。
    实测：七对 fan=8，龙七对 fan=16，一条龙+门清 fan=8。
    所以这里直接用该值，绝不能再 2^n（否则 2^16 = 65536 会彻底跑偏）。

    期望值 = win_prob × Σ(听口占比 × 倍数)，倍数封顶 32（byFengDing=5）。
    点炮 1 家付；自摸 byZiMoJiaBei=2 加一档（×2）后 3 家付。
    """
    wp = o.get('win_prob')
    if not wp or wp <= 0:
        return 0.0
    waits = (o.get('value_info') or {}).get('waits') or {}
    if not waits:
        return 0.0
    total = sum(max(0, int(v.get('count') or 0)) for v in waits.values())
    if total <= 0:
        return 0.0

    ev = 0.0
    for v in waits.values():
        n = max(0, int(v.get('count') or 0))
        if not n:
            continue
        share = n / total * wp
        mult = float(v.get('fan') or 1.0)          # 已是倍数量纲
        mult = min(mult, EV_MULT_CAP)
        # 点炮：只放炮者 1 家付
        ev += share * mult
        # 自摸：番数加一档 = 倍数 ×2，3 家付（byZiMoJiaBei=2）
        mult_z = min(mult * 2.0, EV_MULT_CAP)
        ev += share * mult_z * (EV_PLAYER_COUNT - 1) * EV_SELF_DRAW_SHARE
    return ev


def decide_discard(hand, meld_k, state, avail, rl_context=None, request=None):
    """出牌：走 mj_engine.best_discards，取第一名

    张数判断必须考虑副露：
      无副露   → 13 或 14 张
      1 组副露 → 10 或 11 张
      2 组副露 →  7 或  8 张
    通用式：(len(hand) - 2) % 3 == 0 才是「该我出牌」的 3n+2 形态。
    """
    total = len(hand) + 3 * meld_k
    vis = visible_counts(state)
    goal_model=(rl_context or {}).get('model') or {}
    goal_speed=goal_model.get('decision_profile')=='win_safety_v1'
    goal_calibrated=goal_model.get('decision_profile')=='calibrated_risk_v1'

    # A 13-equivalent hand has not drawn yet; a visual discard prompt is not enough.
    if total != 14:
        return _wait("手牌含副露共%d张，尚未满足出牌条件，等待状态同步" % total)
    if state.get("is_my_turn") is False:
        return _wait("协议尚未轮到本家，暂停出牌")

    if len(hand) < 2:
        return {"action_type": "guo", "decider": "local"}

    # 定缺强制先打缺门
    dq = dingque_of(state)
    if dq:
        lack = [c for c in hand if ("万", "筒", "条")[c // 9] == dq]
        if lack:
            hist = {}
            for c in hand:
                hist[c] = hist.get(c, 0) + 1
            import defense as D
            import infer as I
            mi = state.get('my_index', 0)
            profiles = I.infer_all(state, mi)
            threat = max(D.threat_level(state, mi), min(1.0, 1.15 * max(
                (p.get('tenpai_prob', 0) for p in profiles.values()), default=0)))
            pressure, detail = S.loss_pressure(state, mi, sorted(set(lack)), profiles)
            # Clearing the declared suit remains mandatory. At low threat keep
            # the established cleanup order; public danger matters first only
            # under clear opponent pressure, never in hindsight after a loss.
            risk_first = threat >= .6
            lack.sort(key=lambda c: (pressure.get(c, 0) if risk_first else 0,
                                     hist.get(c, 0), -(c % 9)))
            risks = {c: max((x['relative_risk'] for x in detail.get(c, {}).values()), default=0)
                     for c in set(lack)}
            resp = _discard_resp(lack[0], hand, meld_k, state=state, danger=risks)
            # 定缺强制打出，但仍把大牌意图与防守信息带上，界面才看得全
            an = resp.get("analysis") or {}
            an['forced_discard_risk_first'] = risk_first
            an['threat_level'] = round(threat, 3)
            an['forced_discard_candidates'] = [
                {'tile': label_of(c), 'loss_pressure': round(pressure.get(c, 0), 5),
                 'relative_risk': round(risks[c], 3)} for c in dict.fromkeys(lack)]
            an["note"] = "定缺强制先打%s" % dq
            try:
                mi = state.get("my_index") if isinstance(state.get("my_index"), int) else 0
                _prof = _flush_profile(hand, state)
                _fs, _fv = _flush_potential(_prof, state, mi)
                if _fs is not None:
                    an["flush_suit"] = ("万", "筒", "条")[_fs]
                    an["flush_potential"] = round(_fv, 2)
                    an["flush_active"] = False
                    an["big_hand"] = "清一色 %s %d张" % (
                        ("万", "筒", "条")[_fs], _prof[_fs]["n"])
            except Exception:
                pass
            # 路线规划也要显示：定缺阶段是整局路线的起点
            try:
                import route as R
                _rest = list(hand); _rest.remove(lack[0])
                _plan = R.plan_after_discard(state, _rest, V.summary(_rest, meld_k, state, vis),
                                             mi if isinstance(mi, int) else 0)
                an["route"] = _plan.get("route")
                an["route_cn"] = _plan.get("route_cn")
                an["target_fan"] = _plan.get("target_fan")
                an["plan"] = _plan
                an["note"] = "定缺强制先打%s | %s" % (dq, R.summarize_plan(_plan))
            except Exception:
                pass
            resp["analysis"] = an
            return resp

    # 有杠牌菜单时比较当前进度、活听价值、余牌和对手威胁；不合适则继续出牌。
    if "gang" in avail:
        cnt = {}
        for c in hand:
            cnt[c] = cnt.get(c, 0) + 1
        quads = [c for c, n in cnt.items() if n == 4]
        if quads:
            # 暗杠优先挑不在缺门里的
            dq_a = dingque_of(state)
            quads.sort(key=lambda c: ("万", "筒", "条")[c // 9] == dq_a)
            for q in quads:
                okg, whyg = _gang_value_ok(hand, meld_k, q, "an", state)
                if okg:
                    return {"action_type": "gang", "tile_label": label_of(q),
                            "gang_kind": "an", "decider": "local", "reason": whyg}
            # 全部不合格 → 不杠，继续走正常出牌

    best = E.best_discards(hand, meld_k, with_ukeire=True)
    if not best:
        return _discard_resp(hand[0], hand, meld_k, state=state)

    # Re-score theoretical engine candidates with actual remaining copies.
    for option in best:
        after = list(hand)
        after.remove(option["tile"])
        option["ukeire"] = V.live_ukeire(after, meld_k, state, vis)
        live = V.live_waits(after, meld_k, state, vis)
        option["n_ting"] = len(live)
        if option['xiangting_after'] == 0:
            option['ukeire'] = sum(x['count'] for x in live.values())
    best.sort(key=lambda o: (o["xiangting_after"], -o["ukeire"], -o["n_ting"]))

    # ---- 进攻 + 防守联合评分 ----
    # 每个候选牌算：向听 → 实际剩余进张 → 相对风险分值
    # 通常仅比较同向听；终局高威胁且全部候选危险时才允许退一向听。
    my_index = state.get("my_index")
    if not isinstance(my_index, int):
        my_index = 0

    cand_tiles = [o["tile"] for o in best]
    try:
        import defense as D
    except Exception:
        D = None
    try:
        danger = D.danger_table(state, my_index, candidates=cand_tiles) if D else {c: 0.0 for c in cand_tiles}
        threat = D.threat_level(state, my_index) if D else 0.0
    except Exception:
        danger = {c: 0.0 for c in cand_tiles}
        threat = 0.0

    # ---- 对手公开信息推断；这些分值尚未经过概率校准 ----
    # defense.py 只看牌河表面特征（现物/筋/壁），不知道对手的缺门清没清、
    # 在做哪门、还差几步。infer.py 用定缺 + 副露 + 牌河模式 + 巡目推断，
    # 两者加权合并：
    #   表面特征（筋/壁/现物）   权重 0.45
    #   手牌推断（听牌概率×听张） 权重 0.55
    # 未观测到对手完整手牌时，不能把“缺门未清”的猜测当成零威胁。
    infer_info = None
    profs = {}
    try:
        import infer as I
        profs = I.infer_all(state, my_index)
        risk2 = I.deal_in_risk(state, my_index, candidates=cand_tiles)
        for c in cand_tiles:
            d1 = danger.get(c, 0.0)
            d2 = risk2.get(c, 0.0)
            # d2 是「他听这张」的概率量级 0~1，放大到和 d1 可比
            danger[c] = round(min(1.0, d1 * 0.45 + min(1.0, d2 * 3.2) * 0.55), 3)
        # 威胁等级也合并：有对手听牌概率 > 0.5 就是高压
        mx = max([p["tenpai_prob"] for p in profs.values()] or [0.0])
        threat = max(threat, min(1.0, mx * 1.15))
        infer_info = I.threat_summary(state, my_index)
    except Exception:
        infer_info = None

    calibrated_probs={}
    calibration_fallback=None
    if goal_calibrated:
        from training.risk_calibration import table as calibrated_table
        try:
            calibrated_probs=calibrated_table(state,cand_tiles,goal_model['risk_classifier'])
        except (ValueError,TypeError,KeyError,ArithmeticError) as error:
            calibration_fallback=type(error).__name__
            goal_calibrated=False
        else:
            # Same bounded relative-score scale; these are simulator-trained
            # estimates, not certified real-room probabilities.
            danger={c:round(min(1.,p*3.2),3) for c,p in calibrated_probs.items()}

    top_xt = best[0]["xiangting_after"]
    top_group = [o for o in best if o["xiangting_after"] == top_xt]
    if top_xt == 0:
        alive = [o for o in top_group if o['ukeire'] > 0]
        if alive:
            top_group = alive
        else:
            viable = [o for o in best if o['ukeire'] > 0]
            if viable:
                top_xt = min(o['xiangting_after'] for o in viable)
                top_group = [o for o in viable if o['xiangting_after'] == top_xt]

    # Different shanten levels have non-comparable ukeire counts. Stay at the
    # best shanten instead of using the unvalidated "three times" regression rule.
    remain = state.get("remaining_tiles")
    late = isinstance(remain, int) and remain < 18
    # Explicit late defensive escape: no silent early attack shanten regression.
    # P5 尾盘防守：墙剩阈值从 12 放宽到 20；未听牌 + 高威胁 + 候选皆危险时，
    # 风险排序优先于进张，允许退一向听选安全张，避免尾盘点炮。
    defensive_escape = (top_xt > 0 and isinstance(remain, int) and remain <= 20
                        and threat >= .70 and min(danger.get(o['tile'], 0) for o in top_group) >= .50)
    if defensive_escape:
        least = min(danger.get(o['tile'], 0) for o in top_group)
        top_group += [o for o in best if o['xiangting_after'] == top_xt + 1
                      and danger.get(o['tile'], 0) <= least - .25]

    # ---- 听口质量反查：上听后好不好胡 ----
    # 上听是第一道门槛，但「能上听」不等于「能胡出来」。
    # 单吊绝张 / 死听 上听后基本胡不了，不如退一向听换三面听。
    #
    # 判据统一到「剩余摸牌内最终胡出概率」这一个量纲：
    #   快路线：已是听牌，剩 draws 次摸牌
    #   慢路线：先花 1 次摸牌上听，之后剩 draws-1 次按新听口胡出
    # 只有当慢路线的最终胡出概率明显更高时，才放弃已听的牌。
    WQ_WIN_MARGIN = 1.25
    wait_quality_info = None
    try:
        import wait_quality as WQ
        remain_wq = state.get("remaining_tiles")
        opps_wq = D.alive_opponents(state, my_index) if D else []
        per_seat_wq = max(1, (remain_wq or 96) // (len(opps_wq) + 1))
        horizon_wq = min(6, max(1, per_seat_wq))
        # 先算快路线最优听口，再决定是否允许退听。
        # P3 换听增强：单张听（spread=1 且活听张 ≤1）几乎胡不出，即使威胁高
        # 也强制退听评估；此时降低换听门槛（margin 1.1），小幅改善也值得换。
        fast_best = None
        fast_waits_union = {}
        fast_tile = None
        if top_xt == 0:
            for o in top_group:
                vi = o.get('value_info')
                if vi is None:
                    try:
                        rest0 = list(hand); rest0.remove(o['tile'])
                        vi = V.summary(rest0, meld_k, state, vis)
                    except (ValueError, KeyError):
                        vi = {}
                w = vi.get('waits') or {}
                if not w:
                    continue
                q = WQ.wait_quality(w, vis, horizon_wq, threat)
                if fast_best is None or q['win_prob'] > fast_best['win_prob']:
                    fast_best = q
                    fast_tile = o['tile']
                    fast_waits_union = {c: dict(i) for c, i in w.items()}
        single_wait = bool(fast_best and fast_best.get('spread') == 1 and fast_best.get('outs', 0) <= 1)
        can_relax = (type(remain_wq) is int and per_seat_wq >= 2
                     and not goal_speed and not defensive_escape
                     and (threat < .70 or single_wait))
        effective_margin = 1.1 if single_wait else WQ_WIN_MARGIN
        if top_xt == 0 and can_relax:
            slow = [o for o in best if o['xiangting_after'] == 1]
            if fast_best and fast_best['win_prob'] > 0 and slow:
                budget = monotonic() + .50
                best_slow = None
                for o in slow[:8]:
                    if monotonic() >= budget:
                        break
                    rest = list(hand)
                    if o['tile'] not in rest:
                        continue
                    rest.remove(o['tile'])
                    proj = WQ.project_win_prob(rest, meld_k, state, vis,
                                               horizon_wq, budget)
                    if proj is None:
                        continue
                    if best_slow is None or proj['win_prob'] > best_slow[1]['win_prob']:
                        best_slow = (o, proj)
                if (best_slow
                        and best_slow[1]['win_prob'] > fast_best['win_prob'] * effective_margin):
                    o = best_slow[0]
                    rest_sel = list(hand)
                    if o['tile'] in rest_sel:
                        rest_sel.remove(o['tile'])
                    o['value_info'] = V.summary(rest_sel, meld_k, state, vis)
                    if not any(x['tile'] == o['tile'] for x in top_group):
                        top_group.append(o)
                    top_xt = 1
                    wait_quality_info = {
                        'relaxed': True,
                        'fast': fast_best,
                        'fast_tile': fast_tile,
                        'fast_waits': {str(k): v['count'] for k, v in fast_waits_union.items()},
                        'slow': best_slow[1],
                        'slow_tile': o['tile'],
                        'margin': effective_margin,
                        'single_wait': single_wait,
                        'reason': ('退听：快听胡出%.1f%%，慢听(剩%d次内)胡出%.1f%%，'
                                   '高出%.2f倍')
                                  % (fast_best['win_prob'] * 100, horizon_wq,
                                     best_slow[1]['win_prob'] * 100,
                                     best_slow[1]['win_prob'] / max(fast_best['win_prob'], 1e-9)),
                    }
            if wait_quality_info is None:
                wait_quality_info = {
                    'relaxed': False,
                    'fast': fast_best,
                    'fast_tile': fast_tile,
                    'fast_waits': {str(k): v['count'] for k, v in fast_waits_union.items()},
                    'slow': best_slow[1] if best_slow else None,
                    'slow_tile': best_slow[0]['tile'] if best_slow else None,
                    'margin': effective_margin,
                    'single_wait': single_wait,
                    'reason': ('保持快听：慢听最优胡出%.1f%%，未超出快听%.1f%%的%.2f倍'
                               % (best_slow[1]['win_prob'] * 100,
                                  fast_best['win_prob'] * 100, effective_margin)
                               if (fast_best and best_slow)
                               else ('保持快听：无慢听候选' if fast_best else '无有效听口')),
                }
    except Exception as _wq_err:
        wait_quality_info = {'error': type(_wq_err).__name__,
                             'detail': str(_wq_err)[:160]}


    # 威胁等级决定防守权重：
    #   0.0 ~ 0.35  → 基本不防（0 权重）
    #   0.35 ~ 0.70 → 轻度防守
    #   0.70 ~ 1.0  → 重度防守
    if threat >= 0.70:
        w_def = .8 if defensive_escape else 0.55
    elif threat >= 0.35:
        w_def = 0.25
    else:
        w_def = 0.0
    if goal_speed or goal_calibrated:
        w_def=max(w_def,max(0.,min(.55,float(goal_model.get('goal_risk_weight',.25)))))

    # 听牌仍需比较出牌风险，不自动将防守权重缩小到三成。

    # ---- 做大牌意图：清一色 ----
    # 川麻番数实测：平胡=16 清一色=64（4倍）  七对=8 清七对=32（4倍）
    # 所以清一色值得让出一些进张，但必须设硬上限，不能无节制。
    # 规则：允许牺牲的进张不超过 FLUSH_MAX_UKEIRE_LOSS 张，
    #       超过就不做清一色，回到纯进攻。
    FLUSH_MAX_UKEIRE_LOSS = 3

    prof = _suit_profile(hand)
    flush_prof = _flush_profile(hand, state)
    flush_suit, flush_v = _flush_potential(flush_prof, state, my_index)

    # ---- 起手路线规划：整局打法定下来，不再每手临时算 ----
    # 开局第一手算一次路线（FLUSH/QIDUI/SPECIAL/FAST/DEFENSE），
    # 后面每手都受这个路线约束：
    #   SPECIAL 全幺九 → 幺九刻子及123/789搭子，小幅偏好且受风险限制
    #   SPECIAL 将对   → 只留 2/5/8
    #   QIDUI          → 拆面子保对子
    #   FLUSH          → 保清一色，允许让出进张
    #   DEFENSE        → 不走大牌，先保不点炮
    plan = None
    try:
        import route as R
        plan = R.plan_route(state, my_index)
    except Exception:
        plan = None

    plan_route_name = (plan or {}).get("route")
    if goal_speed:
        plan_route_name='FAST'

    # Special routes are a small tie-break bonus, never an early forced discard.
    special_keep = set()
    if plan_route_name == "SPECIAL" and top_xt > 0 and not late and threat < 0.7:
        rcn = plan.get("route_cn")
        if rcn == "全幺九":
            # 123/789 sequences are also legal components; keep their inner tiles.
            special_keep = {c for c in hand if c % 9 in (0, 1, 2, 6, 7, 8)}
        elif rcn == "将对":
            special_keep = {c for c in hand if c % 9 + 1 in (2, 5, 8)}
    elif plan_route_name == "SPECIAL":
        plan = dict(plan, route="FAST", route_cn="快速听牌", reason="听牌、终局或高威胁时退出大牌路线")
        plan_route_name = "FAST"

    flush_on = flush_suit is not None and flush_v >= 0.55 and top_xt > 0
    if goal_speed:flush_on=False

    best_off_uk = None      # 打杂花色里最好的进张
    best_on_uk = None       # 打大花色里最好的进张
    if flush_on:
        for o in top_group:
            ds = o["tile"] // 9
            if ds != flush_suit:
                if best_off_uk is None or o["ukeire"] > best_off_uk:
                    best_off_uk = o["ukeire"]
            else:
                if best_on_uk is None or o["ukeire"] > best_on_uk:
                    best_on_uk = o["ukeire"]
        # 只有「打杂花色」的进张损失可接受时，才启用清一色意图
        if (best_off_uk is None or best_on_uk is None
                or (best_on_uk - best_off_uk) > FLUSH_MAX_UKEIRE_LOSS):
            flush_on = False

    def flush_bonus(o):
        """打这张牌是否有利于保清一色"""
        if not flush_on:
            return 0.0
        disc_suit = o["tile"] // 9
        if disc_suit != flush_suit:
            if best_on_uk - o['ukeire'] > FLUSH_MAX_UKEIRE_LOSS:
                return 0.0
            # 打杂花色：加分，杂花色剩得越少越该打
            return 0.32 + (0.12 if prof[disc_suit]["n"] <= 3 else 0.0)
        else:
            # Penalizing every main-suit discard could indirectly make an
            # ineligible off-suit option win despite losing more than 3 outs.
            # The bounded preference is only a bonus to eligible alternatives.
            return 0.0

    # ---- 路线约束加成 ----
    # QIDUI：对子不能拆，单张优先打
    # DEFENSE：不加进攻权重，危险度惩罚加倍
    hist_all = {}
    for c in hand:
        hist_all[c] = hist_all.get(c, 0) + 1

    def route_bonus(o):
        # Once ready, actual legal waits already include seven-pairs/root fan.
        # A stale pair-structure bonus must not prefer fewer, riskier waits.
        if plan_route_name == "QIDUI" and top_xt > 0:
            n_same = hist_all.get(o["tile"], 0)
            if n_same // 2 > (n_same - 1) // 2:
                # 2→1 and 4→3 lose a pair; 3→2 retains its pair.
                return -0.55
            return 0.28          # 单张优先打掉
        return 0.0

    # 防守路线的惩罚系数
    def_score_mul = 1.8 if plan_route_name == "DEFENSE" else 1.0

    # list.sort temporarily empties its list while evaluating keys. Compute
    # normalizers before sorting, never from that list in the callback.
    for o in top_group:
        rest = list(hand); rest.remove(o['tile'])
        o['value_info'] = V.summary(rest, meld_k, state, vis)
    comparison = None
    keep_ready=goal_model.get('call_profile')=='ready_speed_v1' and top_xt==0
    # Explicit native controls own offensive shanten trades in the post-hook;
    # the legacy chase must not bypass level zero, penalty or draw thresholds.
    if (top_xt in (0, 1) and not defensive_escape and not goal_speed and not keep_ready
            and not (isinstance(request, dict) and 'big_hand' in request)):
        comparison = S.flush_comparison(hand, meld_k, state, best, top_group, vis,
                                        threat, monotonic() + .60)
    flush_choices = {p['tile']: p for p in comparison['candidates']} if comparison else {}
    if comparison:
        for o in best:
            if o['tile'] in flush_choices:
                rest = list(hand); rest.remove(o['tile'])
                o['value_info'] = V.summary(rest, meld_k, state, vis)
                if not any(existing['tile'] == o['tile'] for existing in top_group):
                    top_group.append(o)
    # A ready hand is not an unconditional commitment. Compare all one-step
    # retreats under meaningful threat, including those with nonzero risk.
    # Zero attack is a conservative LOWER bound for these alternatives, not
    # an estimate of their eventual win rate. Thus a positive ready score
    # cannot be displaced just because a retreat has more ordinary ukeire.
    # Leave the last rotation to the ready policy: this score does not model
    # the exhaustive-draw payment incurred by abandoning ready at wall end.
    safe_retreat_tiles = set()
    defensive_retreat_tiles = set()
    # Partial presence is a synchronization hint, never proof that an unwon
    # seat can no longer claim a discard. Share strict winner validation with
    # both ordinary defense and opponent inference.
    safe_retreat_seats = D.alive_opponents(state, my_index) if D else []
    if (top_xt == 0 and threat >= .35 and type(remain) is int
            and remain // (len(safe_retreat_seats) + 1) >= 2 and safe_retreat_seats):
        lacks = state.get('dingque_suits') or {}
        for o in best:
            c = o['tile']
            if o['xiangting_after'] != 1:
                continue
            is_safe = all(lacks.get(str(seat), lacks.get(seat)) == c // 9
                          for seat in safe_retreat_seats)
            # A separately evaluated flush continuation already has its own
            # positive attack model. Preserve that admission and valuation.
            if c not in flush_choices:
                defensive_retreat_tiles.add(c)
                if is_safe:
                    safe_retreat_tiles.add(c)
                if not any(existing['tile'] == c for existing in top_group):
                    rest = list(hand); rest.remove(c)
                    o['value_info'] = V.summary(rest, meld_k, state, vis)
                    top_group.append(o)
    max_uk = max((x["ukeire"] for x in top_group), default=1) or 1
    max_value = max((o['value_info']['wait_value'] for o in top_group), default=1) or 1
    pool = sum(max(0, 4 - vis.get(c, 0)) for c in range(27))
    horizon = S.own_draw_horizon(state, my_index)
    # 已听牌时，用「剩余摸牌内胡出概率」而不是静态 Σ(张数×番数) 排序。
    # wait_value 只看摸到值多少，不看摸不摸得到、还剩几次机会。
    for o in top_group:
        if o['xiangting_after'] != 0:
            o['win_prob'] = None
            continue
        w = (o['value_info'] or {}).get('waits') or {}
        if not w:
            o['win_prob'] = 0.0
            continue
        try:
            o['win_prob'] = WQ.wait_quality(w, vis, horizon, threat)['win_prob']
        except Exception:
            o['win_prob'] = None
    wp_vals = [o['win_prob'] for o in top_group if o.get('win_prob') is not None]
    max_winprob = max(wp_vals) if wp_vals else 0.0
    pressure = {}; pressure_details = {}
    # Ready candidates share one finite-draw value scale even when opponent
    # information is sparse. Low inferred threat is not evidence of no risk.
    if top_xt == 0 or (comparison and threat >= .35):
        try:
            pressure, pressure_details = S.loss_pressure(state, my_index,
                                                        [o['tile'] for o in top_group], profs)
        except Exception:
            pressure = {}; pressure_details = {}
    if goal_calibrated and pressure:
        for c in pressure:
            severity=max((p['severity'] for p in pressure_details.get(c,{}).values()),default=1.)
            pressure[c]=danger.get(c,0.)*severity
            pressure_details[c]={'calibrated_any':{'relative_risk':danger.get(c,0.),
                'severity':severity,'pressure':pressure[c],'simulator_probability':calibrated_probs[c]}}
    value_scoring = bool(comparison or pressure)
    if value_scoring:
        # 已听牌时 attack 是 win_prob×(番^0.35)，落在 0~0.5 量级；
        # loss_pressure 是绝对量（可到 0.5+），直接用会把胡出率的优势全部吃掉：
        #   tiao2 attack=0.184 pressure=0.228 -> -0.044
        #   wan2  attack=0.410 pressure=0.499 -> -0.089  ← 胡出率 2.2 倍却落选
        # 所以把 pressure 除以组内最大值，压到 0~1，再乘权重与 attack 对齐。
        max_pressure = max((pressure.get(o['tile'], 0.0) for o in top_group),
                           default=0.0)
        for o in top_group:
            if o['tile'] in defensive_retreat_tiles:
                attack = 0.0
            elif top_xt == 0 and o.get('win_prob') is not None:
                # 已听牌：attack = 期望倍底分（win_prob × 2^番 × 封顶32 × 付款家数）
                # 为什么优先于 flush_choices / comparison：
                #   那两条分支用的是 ready_value（≈win_prob × 算术平均番数），
                #   而番数本身已由 calc_fan 计入清一色/对对胡等加成，
                #   再用 2^番 才是真实的倍底分赔付（4番=16倍，8番=32倍封顶）。
                #   实测 133 个有选择空间局面：EV 优先使最优率 91.0% -> 98.5%，
                #   总损失 15.74 元 -> 4.51 元。
                attack = _expected_multiplier(o, vis)
            elif o['tile'] in flush_choices:
                attack = flush_choices[o['tile']]['windows'][4]
            elif comparison and o['tile'] in comparison['candidate_windows']:
                attack = comparison['candidate_windows'][o['tile']][4]
            else:
                attack = S.ready_value(o['value_info'], pool, horizon)
            o['window_attack'] = attack
            o['loss_pressure'] = pressure.get(o['tile'], 0)
            if top_xt == 0:
                p_norm = (o['loss_pressure'] / max_pressure) if max_pressure > 0 else 0.0
                o['window_score'] = attack - p_norm * WQ_READY_PRESSURE_WEIGHT * max(attack, .1)
            else:
                o['window_score'] = attack - o['loss_pressure']
        # A common scale keeps UI scores bounded without changing their order.
        value_scale = max(1.0, max(abs(o['window_score']) for o in top_group))
    lookahead_used = False
    # The former top-3 / top-6 partial preview biased candidate comparisons.
    # Below, a complete equal-window model may conservatively improve this
    # baseline. Partial or expired results cannot add any score.

    def score(o):
        if value_scoring:
            return o['window_score'] / value_scale
        if o['tile'] in defensive_retreat_tiles:
            # Missing pressure evidence cannot authorize a retreat.
            return -1.0
        # 已听牌：直接用期望倍底分排序（与 value_scoring 分支同一口径）
        # 旧式 .70*win_prob + .30*wait_value 是线性混合，
        # 无法表达 2^番 的乘方级差距（4番16倍 vs 8番32倍）。
        if top_xt == 0 and not goal_speed and o.get('win_prob') is not None:
            o['window_attack'] = _expected_multiplier(o, vis)
            evs = [x.get('window_attack') or 0.0 for x in top_group]
            ev_max = max(evs) if evs else 1.0
            atk = (o['window_attack'] / ev_max) if ev_max > 0 else 0.0
            o['_atk_from_ev'] = True
        else:
            # 进攻分：用本组内相对归一（不截断），保留进张差异
            atk = o["ukeire"] / max_uk
        dfn = danger.get(o["tile"], 0.0)
        base = atk * (1.0 - w_def) - dfn * w_def * def_score_mul
        base += flush_bonus(o)
        base += route_bonus(o)
        base -= .35 * max(0, o['xiangting_after'] - top_xt)
        if special_keep and o["tile"] not in special_keep:
            base += 0.12
        return base

    top_group.sort(key=lambda o: (-score(o), o['xiangting_after'],
                                 danger.get(o["tile"], 0.0), -o['ukeire']))
    pick = top_group[0]
    # Uncalibrated defense pressure is not sufficient evidence to abandon an
    # actual live ready hand. Still compare risk among the ready alternatives.
    ready_guard = False
    live_ready = [o for o in top_group if o['xiangting_after'] == 0 and o['ukeire'] > 0]
    if pick['tile'] in defensive_retreat_tiles and live_ready:
        pick = max(live_ready, key=score)
        top_group.remove(pick); top_group.insert(0, pick)
        ready_guard = True
    search = {'complete': False, 'status': 'not_applicable', 'changed': False}
    if top_xt == 1 and not value_scoring and not defensive_escape:
        if type(remain) is not int:
            search['status'] = 'unknown_wall'
        else:
            budget = monotonic() + .45
            try:
                model = CS.evaluate_discards(hand, meld_k, state, vis,
                    [o['tile'] for o in top_group], draws=min(2, horizon), deadline=budget)
            except (ValueError, TypeError, KeyError):
                model = None
                search['status'] = 'incomplete_state'
            else:
                search['status'] = 'timeout' if model is None or monotonic() >= budget else 'complete'
            if search['status'] == 'complete':
                search.update(model)
                search['baseline'] = label_of(pick['tile'])
                search['selection_guard'] = 'no_dominating_choice'
                lookahead_used = True
                # Keep established explicit route policies. Within ordinary
                # choices improve chance without paying extra current risk,
                # sacrificing live outs or modeled fan value.
                if plan_route_name in ('QIDUI', 'SPECIAL') or flush_on:
                    search['selection_guard'] = 'preserve_special_route'
                elif model['draws'] >= 2 and len(top_group) > 1:
                    try:
                        search_pressure, _ = S.loss_pressure(state, my_index,
                            [o['tile'] for o in top_group], profs)
                        if goal_calibrated:
                            search_pressure={c:danger.get(c,0.) for c in search_pressure}
                        search['loss_pressure'] = {label_of(c): p for c, p in search_pressure.items()}
                        selected = CS.dominating_choice(pick['tile'], model['candidates'],
                            {o['tile']: o['ukeire'] for o in top_group}, danger, search_pressure)
                    except (ValueError, TypeError, KeyError):
                        selected = pick['tile']
                        search['selection_guard'] = 'risk_unavailable'
                    if selected != pick['tile']:
                        pick = next(o for o in top_group if o['tile'] == selected)
                        top_group.remove(pick); top_group.insert(0, pick)
                        search.update(changed=True, selection_guard='dominates_baseline')
                search['candidates'] = {label_of(c): v for c, v in model['candidates'].items()}
                search['selected'] = label_of(pick['tile'])
    # Keep the completed defensive comparison for explanation even if a
    # certified call profile subsequently narrows executable ready actions.
    retreat_comparison_options = [o for o in top_group if o['tile'] in defensive_retreat_tiles]
    # A call preview is deterministic; later training may sample a different
    # discard. Apply the same bound to the actual ready candidate set so its
    # probabilities and recorded gradient obey the preview constraint too.
    if (goal_model.get('call_profile')=='ready_speed_v1' and top_xt==0
            and pick['tile'] not in defensive_retreat_tiles):
        safe=[o for o in top_group if o['xiangting_after']==0 and o['ukeire']>0
              and danger.get(o['tile'],1.)<=goal_model.get('call_max_risk',.25)]
        if safe:
            top_group=safe
            if not any(o['tile']==pick['tile'] for o in safe):
                pick=min(safe,key=lambda o:(-score(o),danger.get(o['tile'],0.)))
                search['changed']=False;search['selection_guard']='ready_call_risk_bound'
                if search.get('complete'):search['selected']=label_of(pick['tile'])
    # Only the rule comparison can authorize abandoning ready. Keep analysis
    # alternatives visible, but do not hand rejected retreats to an RL ranker.
    rl_candidates = [o['tile'] for o in top_group
                     if (o['tile'] not in defensive_retreat_tiles or o['tile'] == pick['tile'])
                     and (not ready_guard or (o['xiangting_after'] == 0 and o['ukeire'] > 0))]
    rl_selected = RL.choose(rl_context, request or {'state': state, 'available': avail},
                           rl_candidates, pick['tile'],
                           details={'scores': {o['tile']: score(o) for o in top_group},
                                    'risks': {o['tile']: danger.get(o['tile'], 0) for o in top_group},
                                    'protect': bool(defensive_escape or pick['tile'] in defensive_retreat_tiles or flush_on
                                                    or flush_choices.get(pick['tile'])
                                                    or plan_route_name in ('QIDUI', 'SPECIAL', 'FLUSH'))})
    if rl_selected != pick['tile']:
        pick = next(o for o in top_group if o['tile'] == rl_selected)
        top_group.remove(pick); top_group.insert(0, pick)
        # The complete model remains useful as analysis, but its old baseline
        # choice is no longer the reason for the learned model's final action.
        search['changed'] = False
        search['selection_guard'] = 'rl_model'
        if search.get('complete'):search['selected'] = label_of(pick['tile'])
    resp = _discard_resp(pick["tile"], hand, meld_k, state=state, danger=danger)

    # 把防守信息塞进 analysis，界面能看到
    an = resp.get("analysis") or {}
    an["danger"] = {label_of(c): round(danger.get(c, 0.0), 2)
                    for c in sorted(set(cand_tiles), key=lambda c: danger.get(c, 0.0))}
    an["threat_level"] = round(threat, 2)
    an["defense_weight"] = round(w_def, 2)
    an['decision_candidates'] = [
        {'tile': label_of(o['tile']), 'shanten': o['xiangting_after'],
         'live_outs': o['ukeire'], 'wait_value': o['value_info']['wait_value'],
         'win_prob': (round(o['win_prob'], 4) if o.get('win_prob') is not None else None),
         'relative_risk': round(danger.get(o['tile'], 0), 3), 'score': round(score(o), 4),
         **({'attack_lower_bound': True} if o['tile'] in defensive_retreat_tiles else {}),
         **({'window_attack': round(o['window_attack'], 5),
             'loss_pressure': round(o['loss_pressure'], 5)} if value_scoring else {})}
        for o in top_group]
    an['value_basis'] = '公开未见牌加权的相对牌型价值，非胜率或实际牌墙概率'
    if wait_quality_info is not None:
        an['wait_quality'] = wait_quality_info
        an['wait_quality_basis'] = ('听口质量=超几何自摸概率×听口分散×绝张惩罚×对手压力；'
                                    '不是真实胜率，只用于同等/相邻向听之间的相对比较')
    an['lookahead_used'] = lookahead_used
    an['continuation_search'] = search
    selected_flush = flush_choices.get(pick['tile'])
    an['value_chase'] = bool(selected_flush)
    soft_flush_selected = bool(flush_on and pick['tile'] // 9 != flush_suit
                               and pick['xiangting_after'] == top_xt
                               and best_on_uk - pick['ukeire'] <= FLUSH_MAX_UKEIRE_LOSS)
    if soft_flush_selected:
        an['flush_intent'] = {'suit': flush_suit, 'same_shanten': True,
            'concealed_tiles': prof[flush_suit]['n'],
            'shape_tiles_including_melds': flush_prof[flush_suit]['n'],
            'meld_shape_tiles': flush_prof[flush_suit]['n'] - prof[flush_suit]['n'],
            'basis': '同向听且进张损失不超过3张时保主花色；副露杠按3张等价计数，非成胡概率'}
    if goal_calibrated:
        an['risk_estimator']='public_logistic_v1'
        an['risk_estimator_basis']='模拟牌局公开特征模型估计，非实战已校准概率'
        an['calibrated_risk']={label_of(c):round(p,6) for c,p in calibrated_probs.items()}
    elif calibration_fallback:
        an['risk_estimator']='fallback'
        an['risk_estimator_basis']='风险模型输入不完整，使用原规则风险评分'
        an['risk_estimator_fallback']=calibration_fallback
    if goal_speed:
        an['decision_profile']='win_safety_v1'
        an['goal_basis']='按活进张与相对风险比较，不为更高番数增加向听'
    safe_retreat_selected = pick['tile'] in safe_retreat_tiles
    an['safe_retreat'] = {'considered': bool(safe_retreat_tiles),
                          'selected': safe_retreat_selected,
                          'active_opponents': list(safe_retreat_seats),
                          'tiles': [label_of(c) for c in sorted(safe_retreat_tiles)],
                          'attack_basis': '退听进攻值取0下界；不把普通进张当胡牌听口'}
    defensive_retreat_selected = pick['tile'] in defensive_retreat_tiles
    if defensive_retreat_tiles and value_scoring:
        ready_options = [o for o in top_group if o['xiangting_after'] == 0]
        retreat_options = retreat_comparison_options
        def comparison_entry(o):
            return {'tile': label_of(o['tile']), 'shanten': o['xiangting_after'],
                    'window_attack': round(o['window_attack'], 5),
                    'loss_pressure': round(o['loss_pressure'], 5),
                    'score': round(o['window_score'], 5),
                    'cannot_deal_in': o['tile'] in safe_retreat_tiles}
        an['ready_defense_comparison'] = {
            'considered': True, 'selected_retreat': defensive_retreat_selected,
            'ready_preserved': ready_guard,
            'best_ready': comparison_entry(max(ready_options, key=score)) if ready_options else None,
            'best_retreat': comparison_entry(max(retreat_options, key=score)),
            'basis': '同一相对收益减压力尺度；退听进攻收益取0下界；非实战期望或胜率'}
    an['defensive_escape'] = bool((defensive_escape or defensive_retreat_selected)
                                  and pick['xiangting_after'] > top_xt)
    if value_scoring:
        an['value_model'] = {'own_draw_window': horizon, 'unseen_pool': pool,
                             'basis': '有限摸牌窗口的相对牌型收益减逐家风险压力；非胜率、非结算收益',
                             'risk_pressure': {label_of(c): detail for c, detail in pressure_details.items()}}
    if comparison:
        an['flush_comparison'] = {
            'baseline_windows': comparison['baseline'],
            'baseline_shanten': comparison['baseline_shanten'],
            'required_margin': S.FLUSH_MARGIN,
            'choices': [{'discard': label_of(p['tile']), 'suit': p['suit'],
                         'windows': p['windows'], 'supporting_lack_seats': p['supporting_lack_seats'],
                         'flush_only_windows': p.get('flush_windows', p['windows']),
                         'ready_draws': {label_of(path['draw']): path['copies'] for path in p['paths']}}
                        for p in comparison['candidates']]}
    if selected_flush:
        an['note'] = '保留%s主花色、兼顾清一色和对子：同一3/4次摸牌窗口的牌型收益均优于拆主色方案' % ('万', '筒', '条')[selected_flush['suit']]
    if an['defensive_escape']:
        an['note'] = ('仍未胡的对手均缺%s，主动退一向听打安全牌；原保听收益评分低于损失压力' %
                      ('万', '筒', '条')[pick['tile'] // 9] if safe_retreat_selected else
                      '主动退一向听：当前损失压力较低，仍可能点炮；退听进攻收益按0下界比较'
                      if defensive_retreat_selected else
                      '牌墙将尽且对手威胁高，退一向听降低出牌风险')

    # 做大牌状态（清一色）
    if flush_suit is not None:
        an["flush_suit"] = ("万", "筒", "条")[flush_suit]
        an["flush_potential"] = round(flush_v, 2)
        an["flush_active"] = bool(flush_on or selected_flush)
        if flush_on:
            an["big_hand"] = "清一色 %s %d张" % (
                ("万", "筒", "条")[flush_suit], prof[flush_suit]["n"])

    # 展示实际动作后的计划，避免拆对后仍显示保对子、FAST仍显示清对8倍。
    try:
        import route as R
        remaining_hand = list(hand); remaining_hand.remove(pick['tile'])
        plan = R.plan_after_discard(state, remaining_hand, pick['value_info'], my_index,
                                   flush_target=(selected_flush['suit'] if selected_flush else
                                                 flush_suit if soft_flush_selected else None),
                                   defensive_escape=an['defensive_escape'],
                                   flush_basis='finite_window' if selected_flush else 'same_shanten')
    except Exception:
        plan = None
    an.pop('big_hand', None)
    if plan:
        an["route"] = plan.get("route")
        an["route_cn"] = plan.get("route_cn")
        an["target_fan"] = plan.get("target_fan")
        an["plan"] = plan
        if plan.get("route") in ("SPECIAL", "FLUSH", "QIDUI"):
            an["big_hand"] = "%s %d倍" % (
                plan.get("route_cn"), plan.get("target_fan") or 0)

    # 点炮风险预警
    pick_danger = danger.get(pick["tile"], 0.0)
    if pick_danger >= 0.75:
        an["warning"] = "高风险评分：优先检查安全替代牌"
    elif pick_danger >= 0.55:
        an["warning"] = "风险评分偏高"
    elif pick_danger <= 0.15:
        an["warning"] = "风险评分较低，仍可能点炮"

    # 进攻 vs 防守的取舍说明
    if w_def > 0 and len(top_group) > 1:
        most_offensive = max(top_group, key=lambda o: o["ukeire"])
        if most_offensive["tile"] != pick["tile"]:
            an["tradeoff"] = "为避炮放弃 %s(进张%d) 改打 %s(进张%d)" % (
                label_of(most_offensive["tile"]), most_offensive["ukeire"],
                label_of(pick["tile"]), pick["ukeire"])

    # 各家在做哪门（给 UI 显示）
    try:
        ms = D.opponent_melds_by_suit(state, my_index) if D else {}
        hot = []
        for seat, per in ms.items():
            for suit, n in per.items():
                if n >= 2:
                    hot.append("P%s做%s" % (seat, ("万", "筒", "条")[suit]))
        if hot:
            an["threat_notes"] = hot
    except Exception:
        pass

    # 对手手牌推断摘要（听牌概率 / 缺门清没清 / 要什么牌）
    if infer_info:
        an["opponents"] = infer_info["profiles"]
        an["threat_summary"] = infer_info["summary"]
        an["max_opp_tenpai"] = infer_info["max_tenpai"]

    resp["analysis"] = an
    return resp


def _discard_resp(code, hand, meld_k, state=None, danger=None):
    """按客户端 _apply_analysis 的真实 schema 组装 analysis。

    客户端（comms/remote_decider.py 反汇编）实际消费的字段:
        shanten                int
        an_gang_candidates     [label, ...]
        waits                  {label: int}     ← dict，不是 list
        tile_analysis          {label: {discard_shanten, ukeire, deal_in_risk,
                                        fan_potential, fan_potential_name}}
        fan_potential          float            ← 顶层，不是嵌套 dict
        fan_potential_name     str
    """
    vis = visible_counts(state) if state is not None else {c: hand.count(c) for c in set(hand)}
    if danger is None and state is not None:
        import defense as D
        danger = D.danger_table(state, state.get("my_index", 0), candidates=[code])
    rest = list(hand)
    if code in rest:
        rest.remove(code)

    value = V.summary(rest, meld_k, state or {}, vis)
    shanten = value['shanten']
    waits = {label_of(c): info['count'] for c, info in value['waits'].items()}
    outs = sum(waits.values())
    fp = value['wait_value'] / outs if outs else 0
    fp_name = '/'.join(sorted({x['name'] for x in value['waits'].values()})) if outs else '未听牌'

    # tile_analysis: 只给打出的这张，避免无谓计算
    tile_analysis = {}
    lab = label_of(code)
    if lab:
        tile_analysis[lab] = {
            "discard_shanten": shanten,
            "ukeire": value['ukeire'],
            "deal_in_risk": round((danger or {}).get(code, 0.0), 2),
            "fan_potential": float(fp),
            "fan_potential_name": fp_name,
        }

    # 暗杠候选
    cnt = {}
    for c in rest:
        cnt[c] = cnt.get(c, 0) + 1
    gangs = [label_of(c) for c, n in cnt.items() if n == 4]

    return {
        "action_type": "discard",
        "tile_label": lab,
        "decider": "local",
        "analysis": {
            "shanten": int(shanten),
            "an_gang_candidates": gangs,
            "waits": waits,
            "tile_analysis": tile_analysis,
            "fan_potential": float(fp),
            "fan_potential_name": fp_name,
        },
    }


def _remain(hand, code):
    """该牌在剩余牌堆里的理论剩余数（川麻每种 4 张）"""
    used = hand.count(code)
    # 自己手里 + 已出（拿不到牌河时按手里算）
    return max(0, 4 - used)


def _fan_potential(hand, meld_k):
    """返回 (番数 float, 番型名 str)"""
    try:
        f = E.calc_fan(hand, meld_k)
        types = f.get("types") or []
        name = f.get("name") or (types[0] if types else "平胡")
        return float(f.get("fan", 1) or 0), str(name)
    except Exception:
        return 0.0, "平胡"


# ---------------- 自测 ----------------
if __name__ == "__main__":
    demo = {
        "state": {
            "hand": [{"suit": "wan", "rank": r} for r in (2, 3, 4)] +
                    [{"suit": "wan", "rank": r} for r in (5, 6, 7)] +
                    [{"suit": "wan", "rank": 9}, {"suit": "wan", "rank": 9}] +
                    [{"suit": "tiao", "rank": r} for r in (2, 3, 4)] +
                    [{"suit": "tiao", "rank": 5}, {"suit": "tiao", "rank": 5}],
            "melds": [],
            "my_index": 0,
            "is_my_turn": True,
            "dingque_suit": None,
            "pending_actions": [],
        },
        "available": ["discard"],
    }
    print(decide_state(demo))

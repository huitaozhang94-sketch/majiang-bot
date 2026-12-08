"""Stateless, explicitly requested routes layered over validated local decisions.

This module selects actions only from the current menu. Win suggestions and
state-synchronization waits remain owned by the core decider; the native client
owns human win approval. No models, training, simulation or hidden hands are used.
"""
from collections import Counter
from copy import deepcopy
from itertools import combinations
import re

from tile_state import tile_code, visible_counts
import manual_targets as MT


_SUITS = ('万', '筒', '条')
_LACK_ACTIONS = ('dingquewan', 'dingquetong', 'dingquetiao')
_WINS = {'hu', 'zimo'}


def _plan_error(plan):
    if not isinstance(plan, dict):
        return '人工路线格式无效，请重新选择打法'
    if plan.get('mode') not in {'flush', 'seven_pairs', *MT.CONFIG}:
        return '人工路线无效，请重新选择打法'
    if 'suit' not in plan:
        return '人工路线缺少花色字段；七对需显式使用空花色，请重新选择'
    if (type(plan.get('generation')) is not int or plan['generation'] < 0
            or not isinstance(plan.get('scope_id'), str) or not plan['scope_id'].strip()):
        return '人工路线缺少有效的本局标识或选择版本，请重新选择'
    suit = plan.get('suit')
    if plan['mode'] == 'flush' and (type(suit) is not int or suit not in (0, 1, 2)):
        return '清一色必须指定万、筒或条'
    if plan['mode'] == 'seven_pairs' and suit is not None:
        return '七对不接受指定花色，请重新选择'
    if plan['mode'] in MT.CONFIG:
        return MT.valid_plan(plan)
    return None


def _finish(response, plan, status='active', reason='', **details):
    result = deepcopy(response)
    if not isinstance(result.get('analysis'), dict):
        result['analysis'] = {}
    identifiers = {key: deepcopy(plan.get(key)) if isinstance(plan, dict) else None
                   for key in ('mode', 'suit', 'generation', 'scope_id')}
    result['analysis']['manual_plan'] = dict(identifiers, status=status, reason=reason, **details)
    return result


def _blocked(response, plan, reason):
    # Core-validated available wins stay suggestions, even if the target itself
    # has become impossible. The human approval gate decides their execution.
    if response.get('action_type') in _WINS:
        return _finish(response, plan, 'blocked', reason)
    return _finish({'action_type': 'wait', 'decider': 'local', 'reason': reason,
                    'analysis': {'warning': reason}}, plan, 'blocked', reason)


def _menu(body, state):
    pending = state.get('pending_actions') or state.get('pending') or state.get('actions') or []
    return {str(a).lower() for a in list(body.get('available') or []) + list(pending)}


def _lack(state):
    lack = state.get('dingque_suit')
    if type(lack) is not int or lack not in (0, 1, 2):
        seat = state.get('my_index')
        suits = state.get('dingque_suits') or {}
        lack = suits.get(str(seat), suits.get(seat))
    return lack if type(lack) is int and lack in (0, 1, 2) else None


def _snapshot_error(state, hand):
    raw = state.get('hand')
    if not isinstance(raw, list) or len(raw) != len(hand) or not hand:
        return '手牌快照不完整，等待状态同步'
    physical = Counter(hand)
    groups = state.get('melds') or []
    if not isinstance(groups, list):
        return '副露快照不完整，等待状态同步'
    for group in groups:
        if not isinstance(group, dict):
            return '副露快照不完整，等待状态同步'
        codes = [tile_code(t) for t in group.get('tiles') or []]
        if len(codes) not in (3, 4) or None in codes or len(set(codes)) != 1:
            return '副露牌张无法确认，等待状态同步'
        physical.update(codes)
    if any(n > 4 for n in physical.values()) or len(groups) > 4:
        return '牌张超过四张或副露组数无效，等待状态同步'
    if len(hand) + 3 * len(groups) not in (13, 14):
        return '手牌张数与副露不一致，等待状态同步'
    return None


def _pairs_details(profile, C):
    return {'pairs': profile['pairs'], 'quads': profile['quads'],
            'seven_pairs_shanten': profile['shanten'], 'viable': profile['viable'],
            'improving_tiles': {C.label_of(c): n for c, n in profile['improving_tiles'].items()}}


def _opening(hand, state, menu, plan, response, C):
    if state.get('melds') or len(hand) not in (13, 14):
        return _blocked(response, plan, '开局手牌尚未完整，等待13或14张无副露快照')
    target = plan['suit']
    counts = Counter(hand)
    if 'dingque' in menu or menu.intersection(_LACK_ACTIONS):
        allowed = [s for s in range(3) if 'dingque' in menu or _LACK_ACTIONS[s] in menu]
        if plan['mode'] == 'flush':
            allowed = [s for s in allowed if s != target]
            key = lambda s: (sum(c // 9 == s for c in hand), C._suit_profile(hand)[s]['score'], s)
        else:
            key = lambda s: (sum(n // 2 for c, n in counts.items() if c // 9 == s),
                             sum(n for c, n in counts.items() if c // 9 == s), s)
        if not allowed:
            return _blocked(response, plan, '当前定缺按钮不能保留指定路线，请调整打法或等待新菜单')
        suit = min(allowed, key=key)
        reason = ('人工指定清一色，保留%s、定缺%s' % (_SUITS[target], _SUITS[suit])
                  if plan['mode'] == 'flush' else '人工指定七对，定缺时优先保留已有对子')
        return _finish({'action_type': _LACK_ACTIONS[suit], 'suit': suit,
                        'decider': 'local', 'reason': reason}, plan, reason=reason)

    choices = []
    visible = visible_counts(state)
    for suit in range(3):
        for combo in sorted(set(combinations(sorted(c for c in hand if c // 9 == suit), 3))):
            rest = list(hand)
            for code in combo:
                rest.remove(code)
            if plan['mode'] == 'flush':
                # Exchanging target tiles is legal only when neither side suit
                # supplies three tiles. The intended route still stays flush.
                key = (suit == target, C.E.xiangting([c for c in rest if c // 9 == target], 0),
                       C.E.xiangting(rest, 0), sum(counts[c]>=2 and rest.count(c)==1 for c in counts),
                       -sum(rest.count(c)//2 for c in set(rest)), combo)
            else:
                kept = Counter(rest)
                pairs = sum(n // 2 for n in kept.values())
                live = sum(max(0, 4 - visible.get(c, 0)) for c, n in kept.items() if n % 2)
                key = (-pairs, -live, C.E.xiangting(rest, 0), combo)
            choices.append((key, combo))
    if not choices:
        return _blocked(response, plan, '没有同花色三张，不发送非法换牌')
    chosen = min(choices)[1]
    reason = ('人工指定清一色，优先换出同门三张杂色牌' if plan['mode'] == 'flush'
              else '人工指定七对，比较同门三张组合并保留对子；四张算两对')
    if plan['mode'] == 'flush' and chosen[0] // 9 == target:
        reason = '杂色均不足同门三张，只能从目标门换三张；仍按指定清一色保留结构'
    return _finish({'action_type': 'huanpai', 'decider': 'local', 'reason': reason,
                    'huanpai_tiles': [C.label_of(c) for c in chosen],
                    'tile_label': C.label_of(chosen[0])}, plan, reason=reason)


def _discard(hand, state, plan, C):
    import seven_pairs as Q
    import defense as D

    meld_k = len(state.get('melds') or [])
    forced = {c for c in hand if c // 9 == _lack(state)}
    target = plan['suit']
    side = {c for c in hand if c // 9 != target} if plan['mode'] == 'flush' else set()
    preferred = forced or side or set(hand)
    choices = sorted(forced or set(hand))
    visible = visible_counts(state)
    danger = D.danger_table(state, state.get('my_index', 0), candidates=choices)
    ranked = []
    for code in choices:
        rest = list(hand); rest.remove(code)
        if plan['mode'] == 'seven_pairs':
            profile = Q.profile(rest, meld_k, state)
            # A dead six-pair wait must lose to a live pair route. Counts use
            # the pre-discard snapshot, so throwing a tile never frees a copy.
            key = (not profile['viable'], -profile['pairs'],
                   -sum(profile['improving_tiles'].values()), danger.get(code, 0), code)
            details = _pairs_details(profile, C)
        else:
            kept = [c for c in rest if c // 9 == target]
            structure = C.E.xiangting(kept, meld_k)
            improving = sum(max(0, 4-visible.get(draw, 0)) for draw in range(target*9, target*9+9)
                            if visible.get(draw, 0) < 4 and C.E.xiangting(kept+[draw], meld_k) < structure)
            # Ordinary progress breaks ties within the required side clearance;
            # it can never veto the requested route in favor of a mixed hand.
            ordinary = C.E.xiangting(rest, meld_k)
            key = (structure, -improving, ordinary, danger.get(code, 0), code)
            details = {'side_tiles': sum(c // 9 != target for c in rest),
                       'target_structure_shanten': structure,
                       'target_improving_copies': improving}
        ranked.append((key, code, details))
    _, chosen, details = min(row for row in ranked if row[1] in preferred)
    import manual_risk as MR
    risk_scores={c: ((d.get('side_tiles',0) if plan['mode']=='flush' else key[1]), *key)
                 for key,c,d in ranked}
    chosen,risk=MR.guard(hand,state,chosen,risk_scores,C,forced=bool(forced))
    details=next(d for _,c,d in ranked if c==chosen)
    result = C._discard_resp(chosen, hand, meld_k, state=state, danger=danger)
    route = 'FLUSH' if plan['mode'] == 'flush' else 'QIDUI'
    route_cn = '清一色·' + _SUITS[target] if route == 'FLUSH' else '七对'
    reason = ('定缺强制先打%s；' % _SUITS[_lack(state)] if forced else '') + '人工指定' + route_cn
    reason += '，优先清杂色并保留目标门结构' if route == 'FLUSH' else '，保留对子并比较公开未见进张；四张算两对'
    if route == 'QIDUI' and not details['viable']:
        reason += '；当前没有公开未见的直接成对进张，仍保留指定路线，需等待新牌或人工调整'
    result['reason'] = reason
    if risk.get('note'):reason+='；'+risk['note'];result['reason']=reason
    result['analysis']['manual_risk']=risk
    result['analysis'].update(route=route, route_cn=route_cn, note=reason)
    if route == 'QIDUI':
        result['analysis']['an_gang_candidates'] = []
    return _finish(result, plan, reason=reason, **details)


def _label_code(label):
    match = re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)', str(label))
    return tile_code({'suit': match[1], 'rank': int(match[2])}) if match else None


def _target_call_legal(response, hand, state, menu, target, C):
    action = response.get('action_type')
    if action not in ('peng', 'gang') or action not in menu:
        return False
    code = _label_code(response.get('tile_label'))
    if code is None or code // 9 != target or code // 9 == _lack(state):
        return False
    total = len(hand) + 3 * len(state.get('melds') or [])
    if state.get('is_my_turn') is True:
        if action != 'gang' or total != 14:
            return False
        kind = response.get('gang_kind')
        return (kind == 'an' and hand.count(code) == 4
                or kind == 'bu' and code in C._pung_codes(state) and hand.count(code) == 1)
    if state.get('is_my_turn') is not False:
        return False
    offered, _ = C._offered_tile(state, menu, hand, len(state.get('melds') or []))
    normalized = list(hand)
    if total == 14 and offered in normalized:
        normalized.remove(offered)
    return (offered == code and len(normalized) + 3 * len(state.get('melds') or []) == 13
            and (normalized.count(code) in (2, 3) if action == 'peng' else normalized.count(code) == 3))


def _flush_pung(hand, state, menu, plan, C):
    """A target-route pung can be useful even if mixed-suit ready gets worse."""
    if 'peng' not in menu or state.get('is_my_turn') is not False:
        return None
    meld_k = len(state.get('melds') or [])
    target = plan['suit']
    offered, source = C._offered_tile(state, menu, hand, meld_k)
    if offered is None or offered // 9 != target:
        return None
    normalized = list(hand)
    if len(normalized) + 3 * meld_k == 14 and offered in normalized:
        normalized.remove(offered)
    if len(normalized) + 3 * meld_k != 13 or normalized.count(offered) not in (2, 3):
        return None
    remaining, next_state = C.V.pung_state(normalized, offered, state)
    next_state['is_my_turn'] = True
    forced = {c for c in remaining if c // 9 == _lack(state)}
    side = {c for c in remaining if c // 9 != target}
    discards = sorted(forced or side or set(remaining))
    before = C.E.xiangting([c for c in normalized if c // 9 == target], meld_k)
    choices = []
    for discard in discards:
        rest = list(remaining); rest.remove(discard)
        kept = [c for c in rest if c // 9 == target]
        after = C.E.xiangting(kept, meld_k + 1)
        choices.append(((after, sum(c // 9 != target for c in rest), discard), rest))
    if not choices:
        return None
    (after, sides, discard), rest = min(choices)
    # Strict target progress avoids calling just because a target tile appears.
    # In particular, do not turn target-ready into a dead ordinary route.
    if after >= before:
        return None
    visible = visible_counts(next_state)
    if after == 0 and sides == 0 and not any(c // 9 == target and visible.get(c, 0) < 4
                                            for c in C.E.ting_list(rest, meld_k + 1)):
        return None
    reason = '人工指定清一色，碰目标门后清杂色；目标门结构向听%d→%d' % (before, after)
    response = {'action_type': 'peng', 'tile_label': C.label_of(offered),
                'decider': 'local', 'reason': reason, 'offer_source': source,
                'analysis': {'route': 'FLUSH', 'route_cn': '清一色·' + _SUITS[target],
                             'note': reason,
                             'manual_call_comparison': {'target_shanten_before': before,
                                 'target_shanten_after': after, 'side_tiles_after_discard': sides,
                                 'planned_discard': C.label_of(discard)}}}
    return _finish(response, plan, reason=reason)


def apply_manual_plan(body: dict, response: dict) -> dict:
    """Return an isolated manual action, or the exact original for absent/auto.

    Call immediately after ``decider._decide_state`` and before win-value and
    display enrichment. Generation/scope are echoed, never stored globally.
    """
    plan = body.get('manual_plan')
    if plan is None or isinstance(plan, dict) and plan.get('mode') == 'auto':
        return response
    error = _plan_error(plan)
    if error:
        return _blocked(response, plan, error)
    # Late import avoids a module-initialization cycle when decider owns hook.
    import decider as C
    state = body.get('state') or {}
    # Helpers consume the direct lack field; canonicalize its per-seat fallback
    # on a private copy so displayed waits obey the same forced-discard rule.
    lack = _lack(state)
    if lack is not None and (type(state.get('dingque_suit')) is not int
                             or state.get('dingque_suit') != lack):
        state = dict(state, dingque_suit=lack)
    hand = C.hand_from_state(state)
    error = _snapshot_error(state, hand)
    if error:
        return _blocked(response, plan, error)
    menu = _menu(body, state)
    if plan['mode'] in MT.CONFIG:
        return MT.apply(body, response, state, hand, menu, plan, C, _finish, _blocked)
    opening = bool(menu.intersection({'huanpai', 'dingque', *_LACK_ACTIONS}))
    if plan['mode'] == 'seven_pairs' and state.get('melds'):
        return _blocked(response, plan, '已有副露（含暗杠），七对资格已失去；请调整打法')
    if plan['mode'] == 'flush':
        if not opening and _lack(state) == plan['suit']:
            return _blocked(response, plan, '指定清一色花色已定缺，不能完成；请调整打法')
        if any(tile_code(t) // 9 != plan['suit'] for m in state.get('melds') or [] for t in m['tiles']):
            return _blocked(response, plan, '已有异门副露，不能完成指定清一色；请调整打法')
    if response.get('action_type') in _WINS:
        return _finish(response, plan, reason='当前可合法胡牌，保留建议供人工确认')
    if response.get('action_type') == 'wait':
        return _finish(response, plan, reason=response.get('reason') or '等待状态同步')
    if opening:
        return _opening(hand, state, menu, plan, response, C)
    if plan['mode'] == 'flush':
        if _target_call_legal(response, hand, state, menu, plan['suit'], C):
            return _finish(response, plan, reason='人工指定清一色，仅接受目标门的合法碰杠')
        proposed = _flush_pung(hand, state, menu, plan, C)
        if proposed is not None:
            return proposed
    if ('discard' in menu and state.get('is_my_turn') is not False
            and len(hand) + 3 * len(state.get('melds') or []) == 14):
        return _discard(hand, state, plan, C)
    if menu.intersection({'guo', 'pass'}):
        reason = ('人工指定七对，保持门清，不碰不杠' if plan['mode'] == 'seven_pairs'
                  else '人工指定清一色，不碰杠杂色；先过牌等待合法出牌菜单')
        return _finish({'action_type': 'guo', 'decider': 'local', 'reason': reason}, plan, reason=reason)
    return _blocked(response, plan, '当前菜单没有符合指定路线的合法动作，等待新菜单或人工调整')

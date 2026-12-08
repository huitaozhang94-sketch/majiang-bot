"""Public wait inventory, with explicit uncertainty about opponents and wall."""
import re
import mj_engine as E
import decision_value as V
import infer as I
from tile_state import tile_code, visible_counts

SUITS = ('万', '筒', '条')


def _label(code):
    return 'Tile(%s,%d)' % (('wan', 'tong', 'tiao')[code//9], code%9+1)


def _human(code):
    return '%d%s' % (code%9+1, SUITS[code//9])


def _from_label(label):
    m = re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)', str(label or ''))
    return (('wan', 'tong', 'tiao').index(m[1])*9+int(m[2])-1) if m else None


def _holders(state, code, profiles):
    me = state.get('my_index')
    if type(me) is not int or not 0 <= me < 4:
        return []
    lacks = state.get('dingque_suits') or {}
    groups = state.get('opponent_melds') or {}
    won = {x for x in state.get('won_players') or [] if type(x) is int and 0 <= x < 4}
    result = []
    for seat in range(4):
        if seat == me:
            continue
        evidence = []
        lack = lacks.get(str(seat), lacks.get(seat))
        if lack == code//9:
            evidence.append('定缺该门，不作成牌需求，但仍可能暂持待打')
        else:
            per = groups.get(str(seat), groups.get(seat, []))
            same = sum(any((c := tile_code(t)) is not None and c//9 == code//9
                           for t in m.get('tiles') or []) for m in per if isinstance(m, dict))
            profile = profiles.get(seat) or {}
            if same:
                evidence.append('已有%d组同门副露，可能留用该门搭子' % same)
            if profile.get('main_suit') == code//9 and profile.get('main_conf', 0) >= .4:
                evidence.append('公开线索显示可能留用该门，未验证暗手占用张数')
            if not evidence:
                evidence.append('暗手未知，可能占有未见牌')
        if seat in won:
            evidence.append('已胡；其未公开暗牌也不能计作牌墙可摸牌')
        result.append({'seat': seat, 'evidence': evidence})
    return result


def describe(body, response):
    """Describe exact unseen counts; never infer exact copies left in the wall.

    For a discard, the counts are conditional on the suggested discard. For a
    self draw, future waits are conditional on discarding that drawn tile.
    A legal current fourth-copy win remains available independently of unseen.
    """
    state = body.get('state') or {}
    unavailable = {'status': 'unavailable', 'waits': [], 'total_unseen': None,
                   'display_text': '', 'basis': '当前阶段不能确定听口'}
    available = {str(x).lower() for x in body.get('available') or []}
    for alias in ('pending_actions', 'pending', 'actions'):
        available.update(str(x).lower() for x in state.get(alias) or [])
    me = state.get('my_index')
    if type(me) is int and (type(state.get('dingque_suit')) is not int
                           or state.get('dingque_suit') not in (0, 1, 2)):
        lacks = state.get('dingque_suits') or {}
        fallback = lacks.get(str(me), lacks.get(me))
        if type(fallback) is int and fallback in (0, 1, 2):
            state = dict(state, dingque_suit=fallback)
    winners = state.get('won_players') or []
    if (state.get('game_over') or (type(me) is int and me in winners)
            or response.get('action_type') == 'huanpai'
            or str(response.get('action_type') or '').startswith('dingque')
            or 'huanpai' in available or any(x.startswith('dingque') for x in available)):
        return unavailable
    hand = [tile_code(t) for t in state.get('hand') or []]
    if not hand or any(c is None for c in hand):
        return unavailable
    meld_k = len(state.get('melds') or [])
    visible = visible_counts(state)
    action = response.get('action_type')
    reference = 'current_hand'
    prefix = '当前听口'
    current = None
    if action == 'discard':
        discarded = _from_label(response.get('tile_label'))
        if discarded not in hand:
            return unavailable
        hand = list(hand); hand.remove(discarded)
        reference = 'after_suggested_discard'
        prefix = '按建议出牌后的听口'
    elif action in ('hu', 'zimo'):
        from decider import _offered_tile
        merged = available | {'hu'} | set(state.get('pending_actions') or [])
        offered, source = _offered_tile(state, merged, hand, meld_k)
        is_self = action == 'zimo' or state.get('is_my_turn') is True
        winning = tile_code(state.get('drawn_tile')) if is_self else offered
        if winning is None:
            winning = _from_label(response.get('tile_label'))
        complete = list(hand)
        if len(hand)+3*meld_k == 13 and winning is not None:
            complete.append(winning)
        if not E.is_hu(complete, meld_k) or not V.legal_suits(complete, state):
            return unavailable
        current = {'tile': _label(winning) if winning is not None else None,
                   'available_now': True}
        if not is_self and winning is not None and len(hand)+3*meld_k == 13:
            # An explicit offer is public even before it reaches the river.
            # Owner ambiguity blocks inference of a win, but must not count
            # an already visible last river tile a second time.
            public = dict(state, pending_tile=None, last_tile=None)
            recovered, recovered_source = _offered_tile(public, merged, hand, meld_k)
            river = state.get('river')
            at_river_tail = isinstance(river, list) and bool(river) and tile_code(river[-1]) == winning
            if source in ('pending_tile', 'last_tile') and not (
                    at_river_tail or recovered == winning and recovered_source == 'river+opponent_discard'):
                visible = dict(visible)
                visible[winning] = min(4, visible.get(winning, 0)+1)
        if len(hand)+3*meld_k == 14:
            if winning is None or winning not in hand:
                return dict(unavailable, status='current_win', current_win=current,
                            display_text='当前这张仍可胡；后续听口须在选择弃牌后重算。')
            hand = list(hand); hand.remove(winning)
        if is_self:
            reference = 'discard_current_draw_reference'
            prefix = '若打回摸入张，参考听口'
    if len(hand)+3*meld_k != 13:
        return unavailable
    theoretical = [c for c in E.ting_list(hand, meld_k) if V.legal_suits(hand+[c], state)]
    try:
        profiles = I.infer_all(state, me) if type(me) is int else {}
    except (ValueError, TypeError, KeyError):
        profiles = {}
    rows = []
    for code in theoretical:
        unseen = max(0, 4-visible.get(code, 0))
        rows.append({'tile': _label(code), 'seen': min(4, visible.get(code, 0)),
                     'unseen': unseen, 'wall_lower': 0, 'wall_upper': unseen,
                     'possible_holders': _holders(state, code, profiles)})
    total = sum(row['unseen'] for row in rows)
    status = 'ready' if total else 'dead' if rows else 'not_ready'
    if current:
        status = 'current_win'
    if rows:
        parts = ['%s未见%d' % (_human(code), row['unseen'])
                 for code, row in zip(theoretical, rows)]
        lines = [prefix+'：'+'、'.join(parts)+'（共%d张）。' % total,
                 '公开未见不等于牌墙：每种实际在墙0至其未见张数，也可能在对手暗手中。']
        retaining = sorted({holder['seat'] for row in rows for holder in row['possible_holders']
                            if any('留用' in e for e in holder['evidence'])})
        if retaining:
            lines.append('留用提示：%s有同门公开线索，不能把全部未见张当作可摸进张。' %
                         '、'.join('P%d' % p for p in retaining))
        if total == 0:
            lines.append('未来已无公开未见活口；' + ('不影响当前这张可胡。' if current else
                         '继续听原张缺乏库存支持。'))
    else:
        lines = ['当前未成合法听牌，暂没有可胡张清单。']
    if current:
        lines.insert(0, '当前这张仍可胡；下面未见数不包含已到手或已到桌上的这次机会。')
    return {'status': status, 'reference': reference, 'waits': rows,
            'total_unseen': total, 'current_win': current,
            'display_text': '\n'.join(lines),
            'basis': '可见库存精确计数；对手留用仅公开信息提示，非暗手透视、实际牌墙或校准概率'}

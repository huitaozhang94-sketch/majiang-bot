"""Pure display-only probabilities under explicit public-unseen sampling assumptions.

No policy selection, action edits, opponent-hand inference or actual win-rate claim.
At most the chosen discard and one existing policy alternative are evaluated.
"""
import re

import mj_engine as E
import decision_value as V
import strategy_value as S
from tile_state import tile_code, visible_counts


def hit_chance(unseen_pool, live_outs, draws):
    """P(at least one hit) from uniform draws without replacement, fixed waits."""
    if draws <= 0 or live_outs <= 0:
        return 0.0
    if unseen_pool <= 0:
        return None
    outs = min(int(live_outs), int(unseen_pool))
    miss = 1.0
    for i in range(min(int(draws), int(unseen_pool))):
        miss *= max(0, unseen_pool - outs - i) / (unseen_pool - i)
    return max(0.0, min(1.0, 1.0 - miss))


def _code(label):
    if not isinstance(label, str):
        return None
    match = re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)', label)
    if not match:
        return None
    return tile_code({'suit': match[1], 'rank': int(match[2])})


def describe_chances(body, response):
    """Describe selected/one alternative discard; return {} for unsupported inputs.

Unseen inventory includes opponents' concealed hands, so it is NOT the wall.
The current discarded copy remains visible. Unknown remaining_tiles gives an
unknown horizon rather than borrowing the policy's assumed horizon.
"""
    if not isinstance(body, dict) or not isinstance(response, dict):
        return {}
    if response.get('action_type') != 'discard':
        return {}
    state = body.get('state')
    if not isinstance(state, dict):
        return {}
    hand = [tile_code(t) for t in state.get('hand') or []]
    meld_k = len(state.get('melds') or [])
    chosen = _code(response.get('tile_label'))
    if (any(c is None for c in hand) or len(hand) + 3 * meld_k != 14
            or chosen is None or chosen not in hand):
        return {}
    forced = {c for c in hand if c // 9 == state.get('dingque_suit')}
    legal = forced or set(hand)
    if chosen not in legal:
        return {}
    # Do NOT call inventory(rest, state): the discarded copy is still public.
    visible = visible_counts(state)
    pool = sum(max(0, 4 - visible.get(c, 0)) for c in range(27))
    horizon = (S.own_draw_horizon(state, cap=4)
               if type(state.get('remaining_tiles')) is int else None)
    horizon = None if horizon is None else min(4, max(0, horizon))

    def describe(code, label):
        rest = list(hand)
        rest.remove(code)
        shanten = E.xiangting(rest, meld_k)
        ready = shanten == 0
        if ready:
            waits = V.live_waits(rest, meld_k, state, visible)
            outs = sum(w['count'] for w in waits.values())
        else:
            # Bounded 27-tile one-step structural improvement, not a hu chance.
            outs = V.live_ukeire(rest, meld_k, state, visible)
        assumption = (
            '公开未见牌含对手暗手，不等于牌墙；假设均匀无放回抽样。'
            '本家摸牌窗口最多4次，按当前活跃人数轮转，不预测碰杠或胡牌改变轮转；'
            '不含他人放炮，不是实际胜率。')
        assumption += ('听口保持不变。' if ready else
                       '一向听仅计能进入合法活听的进张；更远只算结构改善，未清定缺不代表可胡。')
        if horizon is None:
            assumption += '余牌数未知，摸牌机会未知。'
        return {
            'label': label, 'shanten': shanten, 'unseen_pool': pool,
            'live_outs': outs, 'draw_horizon': horizon,
            'outs_kind': ('合法胡牌未见张' if ready else
                         '进入合法活听的进张未见张' if shanten == 1 else '结构改善进张未见张'),
            'self_draw_chance': (hit_chance(pool, outs, horizon)
                                 if ready and horizon is not None else None),
            'improvement_chance': (
                None if ready or horizon is None else
                0.0 if horizon == 0 else outs / pool if pool else None),
            'assumption': assumption,
        }

    selected = describe(chosen, response['tile_label'])
    alternative = None
    analysis = response.get('analysis') or {}
    candidates = analysis.get('decision_candidates') or []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        label = candidate.get('tile')
        code = _code(label)
        if code is not None and code != chosen and code in legal:
            alternative = describe(code, label)
            break
    return {'selected': selected, 'alternative': alternative,
            'basis': '公开未见牌条件模型；不含对手放炮；不是实际胜率'}

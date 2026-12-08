"""Compare reachable hand families using the tiles actually held and still unseen."""

from collections import Counter
from functools import lru_cache

from srv.tile_state import tile_code

SUITS = ('万', '筒', '条')


def _triplet_distance(held, caps, tiles, groups):
    """Fewest new tiles for four pung/kong groups and a separate pair."""
    need = 4 - groups
    triplets = sorted((t for t in tiles if caps[t] >= 3),
                      key=lambda t: min(3, held[t]), reverse=True)
    best = None
    for eye in tiles:
        if caps[eye] < 2:
            continue
        chosen = [t for t in triplets[:need + 1] if t != eye][:need]
        if len(chosen) == need:
            retained = min(2, held[eye]) + sum(min(3, held[t]) for t in chosen)
            missing = 14 - 3 * groups - retained
            best = missing if best is None else min(best, missing)
    return best


@lru_cache(1024)
def _distances(hand, visible, meld_tiles, lack, straight_enabled, terminals_enabled=False):
    from training.native_route_distance import flush_distance, pair_distance
    from manual_targets import _templates

    held = Counter(hand)
    owned = tuple(held[t] for t in range(27))
    caps = tuple(owned[t] + 4 - visible[t] for t in range(27))
    groups = len(meld_tiles)
    exposed = {c // 9 for c in meld_tiles}
    lacks = (lack,) if lack is not None else tuple(s for s in range(3) if s not in exposed)
    rows = {}

    def record(name, suit, missing):
        if missing is not None:
            key = (name, suit)
            rows[key] = min(rows.get(key, missing), missing)

    for missing_suit in lacks:
        if missing_suit in exposed:
            continue
        allowed = [t for t in range(27) if t // 9 != missing_suit]
        def missing_for_templates(mode, suit):
            targets = _templates(mode, suit, missing_suit, groups)
            retained = max((sum(min(held[t], n) for t,n in target) for target in targets
                            if all(caps[t] >= n for t,n in target)), default=None)
            return None if retained is None else 14 - 3 * groups - retained

        if terminals_enabled and all(t % 9 in (0, 8) for t in meld_tiles):
            record('带幺九', None, missing_for_templates('terminals', None))
        if not groups:
            record('七对', None, pair_distance(owned, missing_suit, caps))
        record('对对胡', None, _triplet_distance(held, caps, allowed, groups))
        for suit in range(3):
            if suit == missing_suit:
                continue
            lo = suit * 9
            if not exposed - {suit} and ('清一色', suit) not in rows:
                record('清一色', suit, flush_distance(owned[lo:lo+9], groups, caps[lo:lo+9]))
            if not exposed - {suit} and ('清对', suit) not in rows:
                record('清对', suit, _triplet_distance(held, caps, range(lo, lo + 9), groups))
            if straight_enabled and groups <= 1 and all(caps[t] >= 1 for t in range(lo, lo+9)):
                record('一条龙', suit, missing_for_templates('straight', suit))
    return tuple((name, suit, n) for (name, suit), n in rows.items())


def describe(body, response, C):
    from public_feasibility import inventory_evidence
    from defense import alive_opponents
    state = body.get('state')
    action = response.get('action_type') or ''
    if (not isinstance(state, dict) or body.get('ruleset') != 'sichuan' or state.get('game_over')
            or action not in ('huanpai','discard','dingquewan','dingquetong','dingquetiao')):
        return None
    me = state.get('my_index')
    melds = state.get('melds')
    raw_hand = state.get('hand')
    winners = state.get('won_players', [])
    options = state.get('room_options') or {}
    if not isinstance(raw_hand, list) or not isinstance(winners, list) or not isinstance(options, dict):
        return None
    hand = [tile_code(t) for t in raw_hand]
    if (not isinstance(melds, list) or None in hand or len(hand) + 3 * len(melds) not in (13, 14)):
        return None
    if type(me) is int and me in range(4):
        evidence = inventory_evidence(state)
        if not evidence['verified']:
            return None
        active = alive_opponents(state, me)
        if not active or any((x.get('seat', x.get('index')) if isinstance(x, dict) else x) == me
                             for x in winners):
            return None
        visible = tuple(evidence['counts'].get(c, 0) for c in range(27))
    else:
        # The client's first exchange can precede seat assignment. At that
        # point a pristine board still supplies the complete public inventory.
        missing_seat = me is None or (type(me) is int and me == -1)
        if (not missing_seat or action != 'huanpai' or body.get('available') != ['huanpai']
                or melds or state.get('won_players') != [] or state.get('game_over') is not False
                or state.get('river') != []
                or state.get('dingque_suits') != {} or state.get('dingque_suit') in (0,1,2)
                or any(not isinstance(state.get(k),dict) or any(v != [] for v in state[k].values())
                       for k in ('discards','opponent_melds'))):
            return None
        owned = Counter(hand)
        if any(c not in range(27) or n > 4 for c,n in owned.items()):
            return None
        visible = tuple(owned[c] for c in range(27))
        active = []
    lack = state.get('dingque_suit')
    lacks = state.get('dingque_suits') or {}
    if not isinstance(lacks, dict):
        return None
    if type(lack) is not int or lack not in range(3):
        lack = lacks.get(str(me), lacks.get(me))
    basis = '换三张前'
    if action.startswith('dingque'):
        lack = ('dingquewan','dingquetong','dingquetiao').index(action)
        basis = '按建议定缺后'
    elif action == 'discard':
        code = C.MS._label_code(response.get('tile_label'))
        if code not in hand or len(hand) + 3 * len(melds) != 14:
            return None
        hand.remove(code)
        basis = '按建议出牌后'
    missing_suit = lack if type(lack) is int and lack in range(3) else None
    meld_tiles = tuple(tile_code(m['tiles'][0]) for m in melds)
    results = _distances(tuple(sorted(hand)), visible, meld_tiles, missing_suit,
                         options.get('byYiTiaoLong') == 1, options.get('byYaoJiuJiangDui') == 1)
    candidates = []
    for name, suit, distance in results:
        peers = [s for s in active if suit is not None and lacks.get(str(s), lacks.get(s)) == suit]
        candidates.append(dict(pattern=name, suit=suit, missing=distance, opponents_lacking_suit=peers))
    if not candidates:
        return None
    candidates.sort(key=lambda r:(r['missing'], -len(r['opponents_lacking_suit']), r['pattern']))
    # One entry per family keeps the compact native panel legible. Include a
    # universally declared lack even when our own starting suit is weak.
    shown = []
    for row in candidates:
        if not any(r['pattern'] == row['pattern'] for r in shown):
            shown.append(row)
    special = next((r for r in candidates if r['pattern'] == '清一色'
                    and len(r['opponents_lacking_suit']) == 3), None)
    if special and special not in shown:
        shown.append(special)
    def format_route(row):
        suit = row['suit']
        return ('%s%s补%d张' % (row['pattern'], SUITS[suit] if suit is not None else '', row['missing']))
    text = basis + '，成牌至少需补入：' + '、'.join(format_route(r) for r in shown) + '。'
    if not active:
        text += '座位及各家定缺尚未确认，当前按起手牌估算。'
    if special:
        text += '三家均缺%s，有机会等到该门弃牌，仍要补齐%d张。' % (SUITS[special['suit']], special['missing'])
    return dict(reference=basis, candidates=candidates, active_opponents=active,
                unknown_lack=missing_suit is None, explanation=text,
                basis='每条路线按公开库存求完整合法牌型的最少新增张数，可摸或碰入；尚未知的定缺取各自最优合法门。此项只比较做牌距离，不预报胡率或净分。')


def annotate(body, response, C):
    try:
        result = describe(body, response, C)
    except (KeyError, IndexError, ValueError, TypeError):
        # Missing or inconsistent wire evidence cannot invalidate an otherwise legal action.
        return response
    if not result:
        return response
    analysis = dict(response.get('analysis') or {}, route_material=result)
    first, sep, rest = (analysis.get('explanation') or '').partition('\n')
    analysis['explanation'] = (first + '\n' + result['explanation'] + sep + rest).strip()[:480]
    return dict(response, analysis=analysis)

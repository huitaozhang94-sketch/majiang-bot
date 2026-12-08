"""Bounded public-information hand evaluation; scores are not win probabilities."""
from copy import deepcopy
from collections import Counter
from functools import lru_cache
from time import monotonic
import mj_engine as E
import room_rules as RR
from tile_state import confirmed_concealed_kong, tile_code, visible_counts
try:
    from engine.draw_context import confirmed_replacement, current_draw_tile
except ModuleNotFoundError as error:
    if error.name not in ('engine', 'engine.draw_context'):
        raise
    from draw_context import confirmed_replacement, current_draw_tile


def tile(code):
    return {'suit': code // 9, 'rank': code % 9 + 1}


def legal_suits(hand, state):
    all_codes = list(hand)
    for meld in state.get('melds') or []:
        all_codes.extend(c for t in meld.get('tiles', []) if (c := tile_code(t)) is not None)
    suits = {c // 9 for c in all_codes}
    lack = state.get('dingque_suit')
    return len(suits) <= 2 and (lack not in (0, 1, 2) or lack not in suits)


def inventory(hand, state):
    snapshot = dict(state, hand=[tile(c) for c in hand])
    return visible_counts(snapshot)


@lru_cache(maxsize=10000)
def _fan(hand, meld_k, groups, menqing_zhongzhang=True, declared_meld_kinds=(),
         duidui_two=False, ka_er=True, juezhang=False, ka_xin=False, winning_tile=None, clear_dui=None,
         replacement=False):
    # Include the supported room switch in the cache key; other settlement
    # options (self-draw additions, caps, payers) are outside this base value.
    result = E.calc_fan(list(hand), meld_k, open_melds=[list(x) for x in groups],
                        room_options={'byMenQingZhongZhang': menqing_zhongzhang,
                                      'byDuiDuiHu2Fan': int(duidui_two),
                                      'byKaErTiao': int(ka_er),
                                      'byHuJueZhangJiaFan': int(juezhang),'byKaXinWu':int(ka_xin)},
                        context={'juezhang': bool(juezhang),'winning_tile':winning_tile,
                                 'gang_shang': 'hua' if replacement else None},
                        declared_meld_kinds=list(declared_meld_kinds),clear_duidui_multiplier=clear_dui)
    return float(result['fan']), result['name']


def _winning_value(complete_hand, meld_k, state, juezhang=False, winning_tile=None, replacement=False):
    """Structural winning value; the caller validates hu and legal suits.

    No unseen-copy filter: a fourth visible winning tile is already available.
    Self-draw additions, payment counts and settlement caps are separate.
    """
    melds = state.get('melds') or []
    groups = tuple(tuple(sorted(tile_code(t) for t in m.get('tiles', [])
                               if tile_code(t) is not None)) for m in melds)
    seat = state.get('my_index')
    kinds = tuple('an' if confirmed_concealed_kong(meld, seat) else 'unknown' for meld in melds)
    options = state.get('room_options') or {}
    menqing_zhongzhang = options.get('byMenQingZhongZhang', 1) != 0
    try:
        fan, name = _fan(tuple(sorted(complete_hand)), meld_k, groups,
                         menqing_zhongzhang, kinds,
                         options.get('byDuiDuiHu2Fan') == 1,
                         options.get('byKaErTiao', 1) != 0, bool(juezhang),
                         options.get('byKaXinWu') == 1, winning_tile, RR.clear_multiplier(state), replacement)
    except ValueError:
        fan, name = 1.0, '副露信息不足，保守估值'
    return {'fan': fan, 'name': name}


def room_limit(state):
    """Only the independently identified setting, separate from raw fan."""
    opts = state.get('room_options') or {}
    if type(opts.get('byFengDing')) is not int or opts['byFengDing'] != 5:
        return None
    return {'fan_cap': 5, 'multiplier_cap': 32,
            'zimo_mode': 'add_fan' if opts.get('byZiMoJiaBei') == 2 else None,
            'basis': 'observed room setting; other compound and special bonuses remain incomplete'}


def _inventory(state):
    from public_feasibility import inventory_evidence
    return inventory_evidence(state, state.get('my_index'))


def is_rob_kong(state):
    """Recognize explicit context only; never infer robbery from inventory."""
    pending = state.get('pending')
    return (state.get('pending_kind') == 'rob'
            or state.get('qiang_gang') is True or state.get('rob_kong') is True
            or isinstance(pending, dict) and pending.get('kind') == 'rob')


def winning_value(complete_hand, meld_k, state, *, winning_tile=None, win_kind=None):
    """Raw known pattern value; absolute-copy bonus requires public proof.

    A current ron may already have been appended to the native concealed list;
    remove that explicitly identified offered copy before inventory validation.
    Missing draw identity or ambiguous/contradictory board keeps base value.
    """
    if win_kind == 'self_draw' and winning_tile is None:
        winning_tile = current_draw_tile(state)
    absolute = False
    if ((state.get('room_options') or {}).get('byHuJueZhangJiaFan') == 1
            and type(winning_tile) is int and 0 <= winning_tile < 27
            and winning_tile in complete_hand
            and win_kind in ('self_draw', 'discard_win')
            and not is_rob_kong(state)):
        original = [tile_code(t) for t in state.get('hand') or []]
        if win_kind == 'self_draw' and (winning_tile not in original
                or state.get('is_my_turn') is not True or state.get('has_drawn') is False):
            return _winning_value(complete_hand, meld_k, state)
        snap = state
        if (win_kind == 'discard_win' and len(original) + 3 * meld_k == 14
                and winning_tile in original):
            original = list(original); original.remove(winning_tile)
            snap = dict(state, hand=[tile(c) for c in original if c is not None])
        evidence = _inventory(snap)
        if evidence['verified'] and None not in original:
            public = evidence['counts'].get(winning_tile, 0)-original.count(winning_tile)
            absolute = public == (3 if win_kind == 'self_draw' else 4)
    confirmed=(winning_tile if type(winning_tile) is int and winning_tile in complete_hand
               and win_kind in ('self_draw','discard_win') and not is_rob_kong(state) else None)
    if win_kind=='self_draw' and (state.get('is_my_turn') is not True or state.get('has_drawn') is False):confirmed=None
    replacement = win_kind == 'self_draw' and confirmed_replacement(state, confirmed)
    return _winning_value(complete_hand, meld_k, state, absolute, confirmed, replacement)


def live_waits(hand, meld_k, state, visible=None):
    visible = inventory(hand, state) if visible is None else visible
    result = {}
    absolute_enabled = (state.get('room_options') or {}).get('byHuJueZhangJiaFan') == 1
    evidence = _inventory(state) if absolute_enabled else None
    held = Counter(hand)
    physical = (evidence is not None and evidence['verified']
                and all(type(n) is int and 0 <= n <= 4 for n in visible.values())
                and all(held[c] <= visible.get(c, 0) for c in held))
    for code in E.ting_list(hand, meld_k):
        count = max(0, 4 - visible.get(code, 0))
        complete = sorted(hand + [code])
        if count and legal_suits(complete, state):
            # Unknown meld details cannot establish a flush or a special pattern.
            # In a hypothetical after-discard state, visible minus the retained
            # concealed hand includes the newly discarded copy as public.
            absolute = physical and visible.get(code, 0)-held[code] == 3
            result[code] = {'count': count, **_winning_value(complete, meld_k, state, absolute, code)}
    return result


def live_ukeire(hand, meld_k, state, visible=None):
    """Structural improving copies, excluding dead/illegal ready destinations.

    At one shanten a draw counts only if some legal subsequent discard leaves
    a legal winning tile with at least one unseen copy. The drawn copy itself
    is consumed before that check. More distant progress remains structural,
    rather than claiming an exhaustive multi-draw win-probability search.
    """
    visible = inventory(hand, state) if visible is None else visible
    base = E.xiangting(hand, meld_k)
    if base != 1 or len(hand) + 3 * meld_k != 13:
        return E.ukeire(hand, meld_k, visible=visible)
    total = 0
    lack = state.get('dingque_suit')
    for draw in range(27):
        copies = max(0, 4 - visible.get(draw, 0))
        if not copies:
            continue
        drawn = hand + [draw]
        if E.xiangting(drawn, meld_k) >= base:
            continue
        next_visible = dict(visible)
        next_visible[draw] = next_visible.get(draw, 0) + 1
        forced = {c for c in drawn if c // 9 == lack}
        for discard, waits in E.waits_by_discard(drawn, meld_k).items():
            if discard not in (forced or set(drawn)):
                continue
            rest = list(drawn); rest.remove(discard)
            if any(next_visible.get(wait, 0) < 4 and legal_suits(rest + [wait], state)
                   for wait in waits):
                total += copies
                break
    return total


def wait_summary(waits, state):
    """Keep structural value; separately bound the own-draw attack scale.

    S models only selfdraw. With a verified 32 cap after x2 selfdraw, a
    structural factor above16 adds no payment. Divide by2 to retain its
    existing base-factor units, not a currency/net-EV claim. Ron, settlement,
    kong comparisons and displayed raw pattern values retain wait_value.
    """
    result = {'waits': waits, 'wait_value': sum(x['count'] * x['fan'] for x in waits.values())}
    limit = room_limit(state)
    if limit is not None and limit['zimo_mode'] == 'add_fan':
        cap = limit['multiplier_cap'] / 2
        result['self_draw_base_wait_value'] = sum(x['count'] * min(x['fan'], cap)
                                                   for x in waits.values())
    return result


def summary(hand, meld_k, state, visible=None):
    """Evaluate a 13-equivalent state (or an incomplete state conservatively)."""
    visible = inventory(hand, state) if visible is None else visible
    xt = E.xiangting(hand, meld_k)
    waits = live_waits(hand, meld_k, state, visible) if xt == 0 else {}
    ukeire = (sum(x['count'] for x in waits.values()) if xt == 0
              else live_ukeire(hand, meld_k, state, visible))
    return {'shanten': xt, 'ukeire': ukeire, **wait_summary(waits, state)}


def discard_options(hand, meld_k, state, visible=None):
    visible = inventory(hand, state) if visible is None else visible
    lack = state.get('dingque_suit')
    forced = {c for c in hand if c // 9 == lack}
    options = []
    for c in sorted(forced or set(hand)):
        rest = list(hand); rest.remove(c)
        result = summary(rest, meld_k, state, visible)
        options.append(dict(result, tile=c))
    return options


def best_summary(hand, meld_k, state, visible=None):
    if len(hand) + 3 * meld_k == 14:
        options = discard_options(hand, meld_k, state, visible)
        return min(options, key=lambda x: (x['shanten'], -x['wait_value'], -x['ukeire']))
    return summary(hand, meld_k, state, visible)


def kong_state(hand, meld_k, code, kind, state):
    """Pure state transition. Never mutates the incoming request snapshot."""
    result = deepcopy(state)
    result['hand'] = [tile(c) for c in hand]
    result['melds'] = deepcopy(state.get('melds') or [])
    after = list(hand)
    for _ in range(1 if kind == 'bu' else 4 if kind == 'an' else 3):
        after.remove(code)
    if kind == 'bu':
        match = next((m for m in result['melds']
                      if len(m.get('tiles', [])) == 3
                      and all(tile_code(t) == code for t in m['tiles'])), None)
        if match is None:
            raise ValueError('supplementary kong needs the existing pung')
        match.update(type='gang', kind='bu', gang_kind='bu', concealed=False, tiles=[tile(code)] * 4)
        next_k = meld_k
    else:
        result['melds'].append({'type': 'gang', 'kind': kind, 'gang_kind': kind,
                                'concealed': kind == 'an', 'tiles': [tile(code)] * 4,
                                'from_who': state.get('my_index') if kind == 'an' else None})
        next_k = meld_k + 1
        if kind == 'ming' and isinstance(result.get('river'), list):
            for i in range(len(result['river']) - 1, -1, -1):
                if tile_code(result['river'][i]) == code:
                    del result['river'][i]
                    break
    result['hand'] = [tile(c) for c in after]
    return after, next_k, result


def pung_state(hand, code, state):
    result = deepcopy(state)
    after = list(hand)
    after.remove(code); after.remove(code)
    result['melds'] = deepcopy(state.get('melds') or [])
    result['melds'].append({'type': 'peng', 'tiles': [tile(code)] * 3})
    result['hand'] = [tile(c) for c in after]
    if isinstance(result.get('river'), list):
        for i in range(len(result['river']) - 1, -1, -1):
            if tile_code(result['river'][i]) == code:
                del result['river'][i]
                break
    return after, result


def draw_lookahead(hand, meld_k, state, visible, max_draw_types=6, deadline=None):
    """One own-draw step over improving types; bounded structural tie-break.

    Uniform weighting across unseen tiles is an assumption, not the actual wall.
    Omitted non-improving outcomes contribute zero. No tile returns to the pool.
    """
    before = E.xiangting(hand, meld_k)
    outcomes = []
    for code in range(27):
        if deadline is not None and monotonic() >= deadline:
            return None
        count = max(0, 4 - visible.get(code, 0))
        if count and E.xiangting(hand + [code], meld_k) < before:
            outcomes.append((count, code))
    outcomes.sort(key=lambda x: (-x[0], x[1]))
    weighted = 0.0
    total = sum(max(0, 4 - visible.get(c, 0)) for c in range(27))
    for count, code in outcomes[:max_draw_types]:
        if deadline is not None and monotonic() >= deadline:
            return None
        drawn = hand + [code]
        next_visible = dict(visible)
        next_visible[code] = next_visible.get(code, 0) + 1
        if E.is_hu(drawn, meld_k) and legal_suits(drawn, state):
            merit = 1.0
        else:
            if deadline is not None and monotonic() >= deadline:
                return None
            options = E.best_discards(drawn, meld_k, with_ukeire=False)
            if deadline is not None and monotonic() >= deadline:
                return None
            lack = state.get('dingque_suit')
            if any(c // 9 == lack for c in drawn):
                options = [o for o in options if o['tile'] // 9 == lack]
            if not options:
                continue
            target = min(o['xiangting_after'] for o in options)
            # Compare at most three continuations, all at the best structure.
            continuations = [o for o in options if o['xiangting_after'] == target][:3]
            best = 0
            for o in continuations:
                if deadline is not None and monotonic() >= deadline:
                    return None
                rest = list(drawn); rest.remove(o['tile'])
                value = summary(rest, meld_k, state, next_visible)
                best = max(best, value['ukeire'])
            merit = min(1.0, best / 40.0)
        weighted += count * merit
    # Cooperative budget: an engine call cannot be interrupted, but its late
    # result must never be used as if the whole preview finished in time.
    if deadline is not None and monotonic() >= deadline:
        return None
    return weighted / total if total else 0.0

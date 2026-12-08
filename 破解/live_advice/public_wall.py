"""Count wall tiles at an unambiguous four-player Sichuan discard decision."""

from collections import Counter

from live_advice.evening_room_scoring import RULES_SHA256
from srv.room_rules import fingerprint
from srv.tile_state import tile_code


def _counts(items):
    if not isinstance(items, list):
        return None
    counts = Counter(tile_code(tile) for tile in items)
    return None if None in counts else counts


def snapshot_wall(state, *, after_discard=False):
    """Reconcile own pre-discard or the caller-confirmed post-discard position."""
    if state.get('won_players') != []:
        return None
    return _partition(state, after_discard=after_discard)


def _partition(state, *, after_discard=False, verify_seats=False):
    """Reserve thirteen equivalent tiles per opponent, plus each fourth Kong tile."""
    me = state.get('my_index')
    own_turn = not after_discard
    if (type(me) is not int or me not in range(4)
            or state.get('is_my_turn') is not own_turn or state.get('game_over') is not False
            or state.get('present_seats') is None
            or not isinstance(state['present_seats'], list)
            or any(type(s) is not int for s in state['present_seats'])
            or sorted(state['present_seats']) != list(range(4))):
        return None
    own, river = _counts(state.get('hand')), _counts(state.get('river'))
    groups, others = state.get('melds'), state.get('opponent_melds')
    history = state.get('discards')
    if (own is None or river is None or not isinstance(groups, list)
            or not isinstance(others, dict) or not isinstance(history, dict)
            or own.total() + 3 * len(groups) != (13 if after_discard else 14)):
        return None
    seen = own + river
    claimed_pungs, possible_kongs = Counter(), Counter()
    attributed = [Counter() for _ in range(4)]
    attributed_kongs = Counter()
    all_discards = Counter()
    meld_tiles = 0
    concealed = own.total()
    for mapping in (others, history):
        keys = [str(key) for key in mapping]
        if len(keys) != len(set(keys)) or any(key not in ('0','1','2','3') for key in keys):
            return None
    for seat in range(4):
        listed = others.get(str(seat), others.get(seat, []))
        if seat == me and listed and listed != groups:
            return None
        melds = groups if seat == me else listed
        if not isinstance(melds, list) or len(melds) > 4:
            return None
        if seat != me:
            concealed += 13 - 3 * len(melds)
        for meld in melds:
            tiles = _counts(meld.get('tiles')) if isinstance(meld, dict) else None
            if not tiles or len(tiles) != 1:
                return None
            code, count = next(iter(tiles.items()))
            kind = str(meld.get('type', '')).lower()
            if count == 3 and kind in ('peng', 'pong', '碰'):
                claimed_pungs[code] += 1
            elif count == 4 and kind in ('gang', 'kong', 'angang', 'minggang', 'bugang',
                                          'an_gang', 'ming_gang', 'bu_gang', '杠'):
                # A previously claimed copy may belong to an open or added Kong.
                possible_kongs[code] += 1
            else:
                return None
            if verify_seats:
                source = meld.get('from_who')
                if type(source) is not int or source not in range(4) or (count == 3 and source == seat):
                    return None
                if source != seat:
                    attributed[source][code] += 1
                    if count == 4:
                        attributed_kongs[code] += 1
            meld_tiles += count
            seen.update(tiles)
        discarded = _counts(history.get(str(seat), history.get(seat, [])))
        if discarded is None:
            return None
        all_discards.update(discarded)
    if verify_seats:
        # Native turn counters count discards, including tiles claimed by another seat.
        turns = state.get('turn_counts')
        seat_keys = {str(p) for p in range(4)}
        if (not isinstance(turns, dict) or len(turns) != 4 or {str(k) for k in turns} != seat_keys
                or {str(k) for k in history} != seat_keys):
            return None
        for seat, claims in enumerate(attributed):
            tiles = history.get(str(seat), history.get(seat))
            n = turns.get(str(seat), turns.get(seat))
            if type(n) is not int or n != len(tiles) or not claims <= _counts(tiles):
                return None
        if not river + claimed_pungs + attributed_kongs <= all_discards:
            return None
    # The ordered river drops claimed tiles. Per-seat discard history keeps them.
    # These are two views of one inventory; adding both would double-count it.
    known_discards = river + claimed_pungs
    if (not known_discards <= all_discards or not all_discards <= known_discards + possible_kongs
            or any(count > 4 for count in seen.values())):
        return None
    wall = 108 - river.total() - concealed - meld_tiles
    if not 0 <= wall <= 55:
        return None
    return dict(tiles=wall, reported_tiles=state.get('remaining_tiles'), source='public_conservation',
                meld_tiles=meld_tiles, concealed_tiles=concealed, river_tiles=river.total())


def retired_wall_bounds(body, *, include_consistent=False):
    """A retired seat holds at most one additional tile from its winning self-draw."""
    state = body.get('state')
    if (not isinstance(state, dict) or body.get('ruleset') != 'sichuan'
            or body.get('available') != ['discard'] or state.get('stage') not in (None, 'discard')
            or state.get('pending_tile') is not None
            or any(state.get(k) and state[k] != ['discard'] for k in ('pending_actions','pending','actions'))):
        return None
    winners = state.get('won_players')
    me = state.get('my_index')
    reported = state.get('remaining_tiles')
    current = state.get('current_player')
    options = state.get('room_options')
    if (not isinstance(winners, list) or len(winners) not in (1, 2)
            or any(type(p) is not int or p not in range(4) or p == me for p in winners)
            or len(set(winners)) != len(winners) or type(reported) is not int or not 0 <= reported <= 55
            or (current is not None and (type(current) is not int or current != me))
            or not isinstance(options, dict) or fingerprint(options) != RULES_SHA256):
        return None
    partition = _partition(state, verify_seats=True)
    if partition is None:
        return None
    upper = partition['tiles']
    lower = max(0, upper - len(winners))
    if not include_consistent and lower <= reported <= upper:
        return None
    line = f'客户端报{reported}张，公开牌可核实余墙范围为{lower}至{upper}张，已胡者自摸人数未确认。'
    return dict(mode='display_only', source='public_conservation', reported_tiles=reported,
                lower=lower, upper=upper, retired_count=len(winners), display_text=line)

"""Count exchanged copies which still cannot be in the wall."""
from collections import Counter, OrderedDict
from threading import RLock

import numpy as np

from live_advice.evening_room_scoring import RULES_SHA256
from live_advice.public_wall import snapshot_wall
from srv.room_rules import fingerprint
from srv.tile_state import tile_code


def _shown_exchange(state):
    tiles = state.get('swap_out_cards')
    direction = state.get('change_type')
    if type(direction) is not int or direction not in (0, 1, 2) or not isinstance(tiles, list) or len(tiles) != 3:
        return None
    codes = [tile_code(t) for t in tiles]
    if None in codes or len({c // 9 for c in codes}) != 1:
        return None
    return tuple(sorted(codes)), direction


class ConfirmedExchange:
    """The wire can retain the previous exchange until the new dingque phase."""
    def __init__(self):
        self._hands = OrderedDict()
        self._lock = RLock()

    def observe(self, body):
        from live_advice.ron_outcome_advice import _hand_key
        state = body.get('state')
        if (not isinstance(state, dict) or not isinstance(body.get('manual_plan'), dict)
                or body.get('ruleset') != 'sichuan' or not isinstance(state.get('won_players'), list)):
            return None
        key = _hand_key(body, state)
        if key is None or not isinstance(body.get('available'), list):
            return None
        menu = body.get('available') or []
        swap = _shown_exchange(state)
        with self._lock:
            if 'huanpai' in menu or state.get('game_over') or state['my_index'] in (state.get('won_players') or []):
                self._hands.pop(key, None)
                return None
            if menu and all(a in ('dingque', 'dingquewan', 'dingquetong', 'dingquetiao') for a in menu):
                own = [tile_code(t) for t in (state.get('hand') or [])]
                if (swap and len(own) in (13, 14) and None not in own and
                        max(Counter(own + list(swap[0])).values()) <= 4 and not state.get('river') and
                        not state.get('melds') and not state.get('won_players') and
                        isinstance(state.get('discards'), dict) and isinstance(state.get('opponent_melds'), dict) and
                        not any((state.get('discards') or {}).values()) and
                        not any((state.get('opponent_melds') or {}).values()) and
                        fingerprint(state.get('room_options') or {}) == RULES_SHA256):
                    if key in self._hands and self._hands[key] != swap:
                        swap = None
                    self._hands[key] = swap
                    self._hands.move_to_end(key)
                    if len(self._hands) > 256:
                        self._hands.popitem(last=False)
                return None
            if not swap or self._hands.get(key) != swap:
                if swap and key in self._hands:
                    self._hands[key] = None
                return None
            if fingerprint(state.get('room_options') or {}) != RULES_SHA256:
                return None
            self._hands.move_to_end(key)
            return swap


def limits(state, swap):
    """Infer physical bounds even if clockwise seat orientation is unknown."""
    if swap is None:
        return {}
    sent, direction = swap
    me = state.get('my_index')
    won = state.get('won_players')
    if (type(me) is not int or me not in range(4) or not isinstance(won, list) or
            any(type(p) is not int or p not in range(4) for p in won) or me in won or
            len(set(won)) != len(won) or len(won) >= 3 or state.get('game_over') is not False):
        return {}
    # Validate river vs. per-seat histories and physical multiplicity. The wall
    # size from this check is deliberately unused when a retired hand is present.
    if not snapshot_wall(dict(state, won_players=[]), after_discard=state.get('is_my_turn') is False):
        return {}
    receivers = [(me+2) % 4] if direction == 2 else [(me+1) % 4, (me+3) % 4]
    own = Counter(map(tile_code, state['hand']))
    river = Counter(map(tile_code, state['river']))
    seen = own + river
    spent = {}
    own_supplied = Counter()
    for p in range(4):
        history = state['discards'].get(str(p), state['discards'].get(p, []))
        spent[p] = Counter(map(tile_code, history))
        groups = state['melds'] if p == me else state['opponent_melds'].get(str(p), state['opponent_melds'].get(p, []))
        for g in groups:
            tiles = list(map(tile_code, g['tiles']))
            seen.update(tiles)
            c, n = tiles[0], len(tiles)
            if p == me:
                own_supplied[c] += n-1  # A pung/kong consumes at least n-1 own copies.
            else:
                spent[p][c] += 2 if n == 3 else 4
    result = {}
    for c, count in Counter(sent).items():
        # Our concealed hand, our previous discards and our meld contributions
        # are distinct physical copies from the ones we gave away at opening.
        disjoint = count + own[c] + spent[me][c] + own_supplied[c]
        retained = max(0, count - max(spent[p][c] for p in receivers))
        unseen = 4 - seen[c]
        cap = min(4-disjoint, unseen-retained)
        if cap < 0:
            return {}
        if cap < unseen:
            retired_min = retained if all(p in won for p in receivers) else 0
            result[c] = dict(sent=count, unseen=unseen, wall_max=cap, outside_wall_min=unseen-cap,
                             possible_receivers=receivers, still_with_receiver_min=retained,
                             retired_min=retired_min, future_access_max=unseen-retired_min)
    return result


def condition(estimate, stock, caps, bounds):
    """Remove known nonwall copies from wall eligibility and conserve all four zone sizes."""
    if not bounds:
        return estimate
    upper = stock.copy()
    for c, row in bounds.items():
        if row['unseen'] != stock[c]:
            return None
        upper[c] = row['wall_max']
    if sum(upper) < caps[0]:
        return None
    ratios = np.divide(estimate[:, 0], stock, out=np.zeros_like(stock), where=stock>0)
    odds = ratios / np.maximum(1e-12, 1-ratios)
    low, high = -35., 35.
    for _ in range(48):
        mid = (low+high)/2
        weight = np.exp(mid)*odds
        wall = upper * weight/(1+weight)
        if wall.sum() < caps[0]:
            low = mid
        else:
            high = mid
    peers = estimate[:, 1:].copy()
    # An opposite-seat exchange also certifies a minimum in that particular hand.
    floor = np.zeros_like(peers)
    for c, row in bounds.items():
        if 'receiver_column' in row:
            floor[c, row['receiver_column']] = row['still_with_receiver_min']
    targets = stock-wall-floor.sum(axis=1)
    columns = caps[1:]-floor.sum(axis=0)
    if min(targets) < -1e-8 or min(columns) < 0:
        return None
    for _ in range(160):
        peers *= np.maximum(targets, 0)[:, None]/np.maximum(peers.sum(axis=1)[:, None], 1e-100)
        peers *= columns/np.maximum(peers.sum(axis=0), 1e-100)
        if np.max(abs(peers.sum(axis=1)-targets)) < 1e-7:
            break
    result = np.column_stack((wall, peers+floor))
    if (not np.isfinite(result).all() or np.max(abs(result.sum(axis=1)-stock)) > 1e-6
            or np.max(abs(result.sum(axis=0)-caps)) > 1e-6 or np.any(result < -1e-9)):
        return None
    return result


def with_columns(bounds, seats):
    return {c:dict(row, receiver_column=seats.index(row['possible_receivers'][0]))
            if len(row['possible_receivers']) == 1 else row for c, row in bounds.items()}

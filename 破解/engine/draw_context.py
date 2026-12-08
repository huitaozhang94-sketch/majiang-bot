"""Pure current-draw evidence shared by native transport and win valuation."""
from collections import Counter
from copy import deepcopy
from threading import RLock

SCHEMA = 'native-current-draw-v1'


def _protocol_tile(value):
    if type(value) is not int or value >> 4 not in (0, 1, 2) or not 1 <= value & 15 <= 9:
        raise ValueError('invalid protocol tile')
    return (0, 18, 9)[value >> 4] + (value & 15) - 1


def _public_tile(value):
    if not isinstance(value, dict):
        raise ValueError('public tile required')
    suit, rank = value.get('suit'), value.get('rank')
    if isinstance(suit, str):
        suit = {'wan': 0, 'tong': 1, 'tiao': 2}.get(suit)
    if type(suit) is not int or suit not in (0, 1, 2) or type(rank) is not int or not 1 <= rank <= 9:
        raise ValueError('invalid public tile')
    return suit * 9 + rank - 1


def _shape(seat, round_number, hand, groups):
    if type(seat) is not int or seat not in range(4) or type(round_number) is not int or round_number < 0:
        raise ValueError('unknown current hand identity')
    if not 1 <= len(groups) <= 4 or len(hand) + 3 * len(groups) != 14:
        raise ValueError('not a complete kong-containing current hand')
    if not any(len(g) == 4 for g in groups):
        raise ValueError('no completed kong')
    if any(len(g) not in (3, 4) or len(set(g)) != 1 for g in groups):
        raise ValueError('unknown public meld')
    if any(n > 4 for n in Counter(hand + [t for g in groups for t in g]).values()):
        raise ValueError('inconsistent own physical inventory')
    return {'seat': seat, 'round': round_number, 'hand': sorted(hand), 'melds': sorted(groups)}


def _native_shape(snapshot):
    seat = snapshot['our_seat']
    if snapshot.get('hand_initialized') is not True or snapshot.get('current_turn') != seat or seat in (snapshot.get('suspected_won') or []):
        raise ValueError('not the active own draw')
    groups = snapshot.get('player_melds') or {}
    groups = groups.get(seat, groups.get(str(seat), []))
    melds = []
    for group in groups:
        kind, card = group[:2]
        size = {'碰': 3, '杠': 4}.get(kind)
        if size is None:
            raise ValueError('unsupported native meld')
        melds.append([_protocol_tile(card)] * size)
    return _shape(seat, snapshot['round'], [_protocol_tile(t) for t in snapshot['hand_tiles']], melds)


def current_draw_tile(state):
    """Return the exact received replacement tile only for its bound state."""
    try:
        if state.get('is_my_turn') is not True or state.get('has_drawn') is False or state.get('game_over'):
            return None
        seat = state.get('my_index')
        if seat in (state.get('won_players') or []):
            return None
        proof = (state.get('rule_context') or {}).get('current_draw')
        if not isinstance(proof, dict) or proof.get('schema') != SCHEMA or proof.get('replacement') is not True:
            return None
        hand = [_public_tile(t) for t in state['hand']]
        groups = []
        for meld in state['melds']:
            if meld.get('type') not in ('peng', 'gang'):
                return None
            group = [_public_tile(t) for t in meld['tiles']]
            if len(group) != (3 if meld['type'] == 'peng' else 4):
                return None
            groups.append(sorted(group))
        shape = _shape(seat, state['round_number'], hand, groups)
        if any(proof.get(k) != v for k, v in shape.items()):
            return None
        draw = proof.get('tile')
        if type(draw) is not int or not 0 <= draw < 27 or draw not in hand:
            return None
        if state.get('drawn_tile') is not None and _public_tile(state['drawn_tile']) != draw:
            return None
        return draw
    except (KeyError, ValueError, TypeError, AttributeError):
        return None


def confirmed_replacement(state, winning_tile):
    """Check one complete offered selfdraw; never use for future waits."""
    return type(winning_tile) is int and current_draw_tile(state) == winning_tile


class CurrentDrawTracker:
    def __init__(self):
        self._proof = None
        self._lock = RLock()
        self._ssl = None

    def clear(self, *_):
        with self._lock:
            self._proof = None
            self._ssl = None

    def observe(self, frame, decoder):
        """Observe complete game frame after native decoding; retain no history."""
        with self._lock:
            self._observe(frame, decoder)

    def _observe(self, frame, decoder):
        try:
            if frame.get('_transport_usable') is False:
                self.clear()
                return
            ssl = frame.get('ssl')
            if not isinstance(ssl, str) or not ssl:
                self.clear()
                return
            if self._ssl is not None and ssl != self._ssl:
                self.clear()
            raw = frame['raw']
            if len(raw) < 8 or raw[7] not in (8, 24) or len(raw) < raw[7]:
                self._proof = None
                return
            wmsg = int.from_bytes(raw[2:4], 'little')
            if frame['direction'] != 'rx':
                if wmsg != 65535:  # Network heartbeat does not change a hand.
                    self._proof = None
                return
            if wmsg in (34, 35, 38, 40, 203, 205, 1001):
                self._proof = None
            if wmsg != 36:
                return
            self._proof = None
            body = raw[raw[7]:]
            if len(body) < 12 or decoder.get_last_send_gang() is not True:
                return
            snapshot = decoder.get_snapshot()
            shape = _native_shape(snapshot)
            if int.from_bytes(body[2:4], 'little') != shape['seat']:
                return
            tile = _protocol_tile(body[4])
            if tile in shape['hand']:
                self._proof = dict(shape, schema=SCHEMA, tile=tile, replacement=True)
                self._ssl = ssl
        except (KeyError, ValueError, TypeError, AttributeError):
            self._proof = None

    def current(self, snapshot):
        with self._lock:
            return self._current(snapshot)

    def _current(self, snapshot):
        try:
            if self._proof is not None and all(self._proof.get(k) == v for k, v in _native_shape(snapshot).items()):
                return deepcopy(self._proof)
        except (KeyError, ValueError, TypeError, AttributeError):
            pass
        self._proof = None
        return None

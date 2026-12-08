"""Shared seven-pairs progress, legal waits and public tile availability."""
from collections import Counter
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
import mj_engine as E
from tile_state import tile_code, visible_counts


def profile(hand, meld_k=0, state=None):
    """Return the seven-pairs view of engine codes or protocol tile dictionaries.

    Four concealed identical tiles count as two pairs, three as one. Shanten is
    the structural 6-pairs count for eligible 13/14-tile hands (otherwise None).
    ``complete`` additionally requires a legal win; an illegal seven-pair shape
    is never viable. Any meld, including a concealed kong, removes eligibility.

    Improvements add a pair after a pair-preserving discard when necessary.
    They must permit a legal <=2-suit hand with dingque cleared. Counts represent
    unseen copies, not guaranteed wall draws. ``near`` is deliberately stricter:
    current hand must already have cleared dingque and contain <=2 suits. A lone
    forbidden discard can leave future prospects viable without locking actions.
    """
    state = state or {}
    raw = list(hand or [])
    codes = [c if type(c) is int and 0 <= c < 27 else tile_code(c) for c in raw]
    valid = all(c is not None for c in codes)
    counts = Counter(c for c in codes if c is not None)
    codes = list(counts.elements())
    pairs = sum(n // 2 for n in counts.values())
    quads = sum(n == 4 for n in counts.values())
    eligible = (valid and len(codes) in (13, 14) and meld_k == 0
                and not state.get('melds') and all(n <= 4 for n in counts.values()))
    dq = state.get('dingque_suit')
    if type(dq) is not int or dq not in (0, 1, 2):
        dq = (state.get('dingque_suits') or {}).get(str(state.get('my_index')),
              (state.get('dingque_suits') or {}).get(state.get('my_index')))
    dq = dq if type(dq) is int and dq in (0, 1, 2) else None
    dq_name = ('万', '筒', '条')[dq] if dq is not None else None

    def legal(hand_codes):
        check = E.check_dingque(hand_codes, dq_name)
        return check['legal'] and check['suit_kinds'] <= 2

    def preserving_discards(hand_codes):
        cnt = Counter(hand_codes)
        must_clear = dq is not None and any(c // 9 == dq for c in cnt)
        for c, n in cnt.items():
            if n % 2 and (not must_clear or c // 9 == dq):
                after = list(hand_codes)
                after.remove(c)
                yield after

    legal_now = legal(codes)
    complete = eligible and pairs == 7 and legal_now and E.is_hu(codes, 0)
    improving = {}
    if eligible and not complete:
        # Keep already-known hand copies visible during hypothetical discards.
        known_hand = Counter(c for t in state.get('hand') or []
                             if (c := tile_code(t)) is not None)
        inventory_state = dict(state)
        inventory_state['hand'] = [
            {'suit': c // 9, 'rank': c % 9 + 1}
            for c, n in (known_hand | counts).items() for _ in range(n)]
        visible = visible_counts(inventory_state)
        bases = [codes] if len(codes) == 13 else preserving_discards(codes)
        for base in bases:
            for c, n in Counter(base).items():
                unseen = max(0, 4 - visible.get(c, 0))
                if n % 2 == 0 or not unseen or c // 9 == dq:
                    continue
                drawn = base + [c]
                if pairs == 6:
                    possible = legal(drawn) and E.is_hu(drawn, 0)
                else:
                    possible = legal(drawn) or any(legal(h) for h in preserving_discards(drawn))
                if possible:
                    improving[c] = unseen
    viable = bool(eligible and (complete or improving))
    return {'eligible': eligible, 'pairs': pairs, 'quads': quads,
            'shanten': 6 - pairs if eligible else None,
            'improving_tiles': improving, 'viable': viable,
            'near': bool(eligible and pairs >= 5 and legal_now and improving),
            'complete': bool(complete), 'legal_suits': legal_now}

"""Public features for locating unseen copies among the wall and three concealed hands."""
from collections import Counter
import numpy as np

from live_advice.public_wall import snapshot_wall
from srv.tile_state import tile_code


FEATURES = ('declared_lack', 'lack_after_other_suit_discard', 'lack_late',
            'central_rank', 'sequence_companions', 'same_tile_unseen',
            'already_discarded_tile', 'discarded_suit_share', 'meld_in_suit',
            'meld_in_other_suit', 'retired', 'retired_suited_meld', 'late_central')


def public_inputs(state, after_discard):
    """Return tile-by-location features, physical margins and seat order, or None for an incomplete board."""
    from public_feasibility import inventory_evidence
    from infer import _sequence_companions
    import decision_value as V

    me, won = state.get('my_index'), state.get('won_players')
    if (type(me) is not int or me not in range(4) or not isinstance(won, list)
            or any(type(s) is not int or s not in range(4) for s in won)
            or me in won or len(set(won)) != len(won) or len(won) >= 3
            or state.get('is_my_turn') is not (not after_discard)
            or state.get('game_over') is not False or state.get('present_seats') is None
            or sorted(state['present_seats']) != [0,1,2,3]):
        return None
    if after_discard and (V.is_rob_kong(state) or state.get('pending_kind') == 'rob'):
        return None
    hand, groups = state.get('hand'), state.get('melds')
    history, lacks, opponents = (state.get(k) for k in ('discards','dingque_suits','opponent_melds'))
    if (not isinstance(hand,list) or not isinstance(groups,list)
            or len(hand) + 3*len(groups) != (13 if after_discard else 14)
            or not all(isinstance(m,dict) for m in (history,lacks,opponents))):
        return None
    evidence = inventory_evidence(state)
    if not evidence['verified']:
        return None
    def field(mapping, seat, default=None):
        return mapping.get(str(seat), mapping.get(seat, default))

    suits = [field(lacks,s) for s in range(4)]
    if any(type(s) is not int or s not in range(3) for s in suits) or suits[me] != state.get('dingque_suit'):
        return None
    if not won:
        board = snapshot_wall(state, after_discard=after_discard)
        if not board:
            return None
        wall = board['tiles']
    else:
        wall = state.get('remaining_tiles')
    if type(wall) is not int or not 0 < wall <= 55:
        return None
    stock = np.array([4-evidence['counts'].get(c,0) for c in range(27)], dtype=float)
    seats = [s for s in range(4) if s != me]
    caps = np.array([wall] + [13-3*len(field(opponents,s,[])) for s in seats], dtype=float)
    extra = int(stock.sum()-caps.sum())
    # With more than one retired seat, do not assign an unlocalized extra
    # winning tile to any particular hand.
    if extra not in (0,len(won)):
        return None
    if extra:
        for i, seat in enumerate(seats,1):
            caps[i] += int(seat in won)
    if abs(caps.sum()-stock.sum()) > 1e-9:
        return None
    x = np.zeros((27,4,len(FEATURES)))
    late = (55-wall)/55
    for i, seat in enumerate(seats,1):
        discarded = [tile_code(t) for t in field(history,seat,[])]
        if None in discarded:
            return None
        counts = Counter(discarded)
        suit_counts = Counter(c//9 for c in discarded)
        meld_suits = [tile_code(m['tiles'][0])//9 for m in field(opponents,seat,[])]
        lack = suits[seat]
        showed_other = bool(len(discarded) - suit_counts[lack])
        for c in range(27):
            suit, rank = divmod(c,9)
            mid = 1-abs(4-rank)/4
            pairs = [min(stock[left],stock[right]) for _,(left,right) in _sequence_companions(c)]
            matching = meld_suits.count(suit)
            x[c,i] = (suit==lack, suit==lack and showed_other, (suit==lack)*late,
                      mid, sum(pairs)/12, stock[c]/4, min(counts[c],3)/3,
                      suit_counts[suit]/max(1,len(discarded)), matching/4,
                      (len(meld_suits)-matching)/4, seat in won, (seat in won)*matching/4, late*mid)
    return x, stock, caps, seats


def distribute(features, stock, capacities, coefficients):
    """Fit tile and zone totals simultaneously. Supports one or a batch of boards."""
    log_odds = np.einsum('...czf,f->...cz',features,coefficients)
    values = np.exp(np.clip(log_odds,-18,18))
    counts = np.asarray(stock)[..., :, None]
    caps = np.asarray(capacities)[..., None, :]
    for _ in range(160):
        values *= counts / np.maximum(values.sum(axis=-1,keepdims=True),1e-100)
        values *= caps / values.sum(axis=-2,keepdims=True)
        if np.max(np.abs(values.sum(axis=-1,keepdims=True)-counts)) < 1e-7:
            break
    return values

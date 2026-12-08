"""Estimate concealed same-seat runs using the public board and marginal tile allocations."""
import math

import numpy as np

from srv.tile_state import tile_code


FEATURES = ('intercept', 'independent_log_odds', 'late', 'eligible_seats',
            'least_unseen', 'mean_unseen', 'central_start', 'strongest_seat_share')
TARGETS = ('run', 'outer_pair')


def observations(state, stock, capacities, seats, allocation):
    """Yield one row per target and run. No concealed opponent tiles enter this function."""
    declared = state['dingque_suits']
    retired = set(state['won_players'])
    river = {tile_code(t) for t in state['river']}
    for suit in range(3):
        for rank in range(7):
            start = suit * 9 + rank
            for target, codes in (('run', (start, start+1, start+2)),
                                  ('outer_pair', (start, start+2))):
                eligible = [(i, seat) for i, seat in enumerate(seats, 1)
                            if seat not in retired and capacities[i] >= len(codes)
                            and declared.get(str(seat), declared.get(seat)) != suit]
                if not eligible or any(stock[c] <= 0 for c in codes):
                    continue
                seat_probs = []
                for i, _ in eligible:
                    # Each unseen copy has a marginal share at this seat. The
                    # product is a reference forecast, before joint calibration.
                    held = [1 - (1 - np.clip(allocation[c, i] / stock[c], 0, 1))**stock[c]
                            for c in codes]
                    seat_probs.append(math.prod(held))
                prior = 1 - math.prod(1 - p for p in seat_probs)
                clipped = min(1-1e-8, max(1e-8, prior))
                x = (1., math.log(clipped / (1-clipped)), 1-capacities[0]/55,
                     len(eligible)/3, min(stock[c] for c in codes)/4,
                     sum(stock[c] for c in codes)/(4*len(codes)), 1-abs(rank-3)/3,
                     max(seat_probs) / max(sum(seat_probs), 1e-12))
                yield dict(target=target, start=start, codes=codes, seats=[s for _, s in eligible],
                           prior=prior, features=x, single_each=all(stock[c] == 1 for c in range(start,start+3)),
                           late_unseen_middle=capacities[0] <= 17 and start+1 not in river)


def predict(features, coefficients):
    return 1 / (1 + np.exp(-np.clip(np.asarray(features) @ coefficients, -36., 36.)))

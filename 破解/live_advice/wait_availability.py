"""Public inventory limits and a seat-conditioned, one-draw-per-seat wait estimate."""
from collections import Counter

from live_advice.public_wall import snapshot_wall
from live_advice.river_horizon import _board_model, _source_weights
from srv.tile_state import tile_code


def _discarder(state):
    river = state.get('river')
    history = state.get('discards')
    if not river or not isinstance(history, dict):
        return None
    pending = state.get('pending_actions')
    response_menu = isinstance(pending, (list, tuple)) and any(
        action in ('peng', 'gang', 'hu', 'tang') for action in pending)
    if not response_menu and state.get('pending_tile') is None:
        return None
    last = tile_code(river[-1])
    if last is None or any(state.get(key) is not None and tile_code(state[key]) != last
                           for key in ('pending_tile', 'last_tile')):
        return None
    seats = [s for s in range(4) if (tiles := history.get(str(s), history.get(s)))
             and isinstance(tiles, list) and tile_code(tiles[-1]) == last]
    return seats[0] if len(seats) == 1 and seats[0] != state.get('my_index') else None


def _source_model(state, stock):
    import infer

    me = state.get('my_index')
    response = state.get('is_my_turn') is False
    board = snapshot_wall(state, after_discard=response)
    if not board:
        return None
    discarder = _discarder(state) if response else me
    lacks = state.get('dingque_suits')
    if discarder is None or not isinstance(lacks, dict):
        return None
    suits = [lacks.get(str(s), lacks.get(s)) for s in range(4)]
    if any(type(v) is not int or v not in range(3) for v in suits) or suits[me] != state.get('dingque_suit'):
        return None
    obs = {k: state[k] for k in ('my_index', 'hand', 'melds', 'opponent_melds', 'discards',
           'river', 'dingque_suit', 'dingque_suits', 'present_seats', 'won_players', 'turn_counts',
           'round_number', 'hand_sizes') if k in state}
    wall = board['tiles']
    obs['remaining_tiles'] = wall
    profiles = infer.infer_all(obs, me)
    if set(profiles) != set(range(4)) - {me}:
        return None
    capacities = {s: 13 - 3 * p['n_melds'] for s, p in profiles.items()}
    if (sum(capacities.values()) + wall != sum(stock)
            or any(profiles[s]['n_hand'] != n for s, n in capacities.items())):
        return None
    turns = [(discarder + offset) % 4 for offset in range(1, min(4, wall) + 1)]
    if wall:
        holds, _, _, _ = _board_model(obs, stock, profiles)
        draws, releases = _source_weights(stock, holds, capacities, wall, True)
    else:
        draws, releases = (0.,) * 27, {}
    return wall, draws, me in turns, {s: values for s, values in releases.items() if s in turns}


def _eligible_seats(state, evidence, suit, *, for_run=True):
    """A four-meld hand can keep a tile for its pair but cannot make another run."""
    lacks = state.get('dingque_suits')
    lacks = lacks if isinstance(lacks, dict) else {}
    won = state.get('won_players')
    winners_known = isinstance(won, list) and all(type(s) is int and s in range(4) for s in won)
    present = state.get('present_seats')
    eligible, uncertain = [], []
    for s in range(4):
        lack = lacks.get(str(s), lacks.get(s))
        known = type(lack) is int and lack in range(3)
        if (s == state['my_index'] or (winners_known and s in won) or (known and lack == suit)
                or (for_run and evidence['four_melds'].get(s, False))):
            continue
        eligible.append(s)
        if not known or not winners_known or not isinstance(present, list) or s not in present:
            uncertain.append(s)
    return eligible, uncertain


def describe(state, waits):
    """Assess integer tile codes without future tiles, opponent hands, or outcome.

    verified means the four-player wall/seat reconciliation supports modeling.
    inventory_verified means the listed public tiles support an upper bound.
    release is the sum of next-draw-then-discard probabilities over seats with
    a draw left in one rotation. It is an expected count, not a ron probability.
    """
    from infer import _sequence_companions
    from mj_engine import tile_name
    from public_feasibility import inventory_evidence

    codes = sorted({c for c in waits if type(c) is int and 0 <= c < 27})
    report = dict(verified=False, inventory_verified=False, tiles={}, text='')
    if not codes:
        return report
    evidence = inventory_evidence(state)
    if (not evidence['verified'] or not isinstance(state.get('melds'), list)
            or not isinstance(state.get('opponent_melds'), dict)):
        report['text'] = '公开库存不完整，听张去向暂时无法判断。'
        return report
    report['inventory_verified'] = True
    stock = tuple(4 - evidence['counts'].get(c, 0) for c in range(27))
    rivers = Counter(tile_code(t) for t in state['river'])
    model = _source_model(state, stock)
    report['verified'] = model is not None
    reported = state.get('remaining_tiles')
    wall = model[0] if model is not None else None
    if wall is not None:
        report['wall_tiles'] = wall
    # A long physical river independently supports a late-game observation
    # when a winner's concealed tiles prevent a reliable wall allocation.
    late = ((wall is not None and wall <= 22) or sum(rivers.values()) >= 33
            or (wall is None and type(reported) is int and 0 <= reported <= 22))
    for code in codes:
        rank, suit = code % 9 + 1, '万筒条'[code // 9]
        maxima, sequences = {}, {}
        eligible, uncertain = _eligible_seats(state, evidence, code // 9)
        for start, pair in _sequence_companions(code):
            label = f'{start}{start+1}{start+2}{suit}'
            maxima[label] = min(stock[c] for c in [code, *pair])
            possible = all(stock[c] > 0 for c in pair)
            sequences[label] = dict(companion_codes=pair, companion_unseen=[stock[c] for c in pair],
                                    companions_possible=possible, max_complete=maxima[label],
                                    possible_seats=eligible if possible else [],
                                    uncertain_seats=uncertain if possible else [])
        unseen = stock[code]
        parts = [f'{tile_name(code)}未见{unseen}张']
        center = f'{rank-1}{rank}{rank+1}{suit}'
        last_copy_without_run = unseen == 1 and not any(maxima.values())
        blocked_by_own = []
        if center in sequences and all(rivers[t] == 3 for t in (code-1, code, code+1)):
            blocked_by_own = [tile_name(t) for t in (code-1, code, code+1) if t in evidence['own_hand']]
        if not unseen:
            parts.append('后续已无此张')
        else:
            if late and not rivers[code]:
                parts.append('后期牌河仍未露面，可能留在暗手')
            if center in maxima and not blocked_by_own and not last_copy_without_run and (unseen == 1 or maxima[center] == 0):
                n = maxima[center]
                parts.append(f'暗区{center}最多{n}组' if n else f'暗区凑不齐{center}')
        if blocked_by_own:
            parts.append(f"牌河{center}各三张，本家手里有{'、'.join(blocked_by_own)}，对手暗手凑不成{center}")
        if last_copy_without_run:
            parts.append(f'未见牌凑不出任何含{tile_name(code)}的顺子')
            pair_seats, _ = _eligible_seats(state, evidence, code // 9, for_run=False)
            if pair_seats:
                parts.append('对手仍可能留作将牌')
        elif (unseen == 1 and center in sequences and eligible
              and sequences[center]['companion_unseen'] == [1, 1]):
            parts.append(f'若同一家握有{center}，{tile_name(code)}较难等到他打出')
        elif unseen <= 1 and center in sequences and sequences[center]['possible_seats']:
            parts.append(f'对手仍可能留{rank-1}{rank+1}{suit}搭子')
        row = dict(unseen=unseen, river_seen=rivers[code], public_text='，'.join(parts),
                   max_sequences=maxima, sequences=sequences,
                   self_draw=None, release=None, release_by_seat={}, wall_expected=None)
        if model is not None:
            _, draws, can_draw, releases = model
            expected = min(float(unseen), wall * draws[code])
            per_seat = {s: rates[code] for s, rates in releases.items()}
            row.update(wall_expected=expected, self_draw=draws[code] if can_draw else 0.,
                       release_by_seat=per_seat, release=sum(per_seat.values()))
            if unseen:
                parts.append(f'模型估计墙内{expected:.1f}张')
        row['text'] = '，'.join(parts)
        report['tiles'][code] = row
    report['text'] = '；'.join(row['text'] for row in report['tiles'].values()) + '。'
    return report


def assess(state, codes):
    return describe(state, codes)['tiles']

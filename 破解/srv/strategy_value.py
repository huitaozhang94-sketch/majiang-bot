"""Public-information policy scores, NOT calibrated win rates or monetary EV.

Ready values use a frozen hand and uniformly sampled unseen copies. Flush paths
expand only the first draw and one discard; omitted outcomes keep zero value.
Loss pressure adds per-opponent heuristic exposure, without a payout-rule claim.
"""
from time import monotonic
import math
import mj_engine as E
import decision_value as V
import defense as D
from tile_state import tile_code

WINDOWS = (3, 4)
FLUSH_MARGIN = 1.10
# Initially disabled; only a complete independent policy evaluation may enable
# this relative preference. It is not a room bonus or calibrated monetary loss.
READY_EXIT_CREDIT = 0.0


def own_draw_horizon(state, my_index=None, cap=4):
    """Own draws AFTER this discard, assuming unchanged turn order/active seats.

    No future kongs, pungs, opponent wins or wall-end adjustments are predicted.
    Unknown wall size retains the policy's capped-window assumption; callers
    displaying probabilities must report unknown instead of presenting it as fact.
    """
    seat = state.get('my_index', 0) if my_index is None else my_index
    won = {x.get('seat', x.get('index')) if isinstance(x, dict) else x
           for x in (state.get('won_players') or [])}
    opponents = D.alive_opponents(state, seat)
    if state.get('game_over') or seat in won or not opponents:
        return 0
    cap = max(0, int(cap))
    remain = state.get('remaining_tiles')
    if type(remain) is not int:
        return cap
    return min(cap, max(0, remain) // (len(opponents) + 1))


def ready_value(value, unseen_pool, draws, *, exit_credit=None):
    """Frozen waits with an optional empirical preference for earlier exit.

    Credit is earned only on a modeled winning hit, like the pattern value.
    Raw fan, settlement and inventory are untouched. Every recursive caller
    uses this same definition. Zero preserves the exact prior computation.
    """
    credit=READY_EXIT_CREDIT if exit_credit is None else exit_credit
    if type(credit) not in (int,float) or not math.isfinite(credit) or not 0<=credit<=4:
        raise ValueError('exit credit must be a finite policy weight in0..4')
    outs = sum(x['count'] for x in value['waits'].values())
    if unseen_pool <= 0 or outs <= 0 or draws <= 0:
        return 0.0
    outs = min(outs, unseen_pool)
    miss = 1.0
    for i in range(min(int(draws), unseen_pool)):
        miss *= max(0, unseen_pool - outs - i) / (unseen_pool - i)
    attack_value = value.get('self_draw_base_wait_value', value['wait_value'])
    result=(1.0 - miss) * attack_value / outs
    return result+(1.0-miss)*credit if credit else result


def flush_continuations(hand, meld_k, state, visible, suit, deadline=None):
    """All nine possible main-suit draws after keeping one off-suit tile.

    Returns None on timeout, [] when ineligible. Each continuation is a fully
    legal 13-equivalent flush ready hand, including the real declared melds.
    """
    if deadline is not None and monotonic() >= deadline:
        return None
    off = [c for c in hand if c // 9 != suit]
    if len(off) != 1 or E.xiangting(hand, meld_k) != 1:
        return []
    groups = state.get('melds') or []
    if len(groups) != meld_k:
        return []
    for meld in groups:
        codes = [tile_code(t) for t in meld.get('tiles') or []]
        # Sichuan has pung/kong, no chow. Unknown groups cannot prove a flush.
        if (len(codes) not in (3, 4) or any(c is None or c // 9 != suit for c in codes)
                or len(set(codes)) != 1):
            return []
    paths = []
    for draw in range(9 * suit, 9 * suit + 9):
        if deadline is not None and monotonic() >= deadline:
            return None
        copies = max(0, 4 - visible.get(draw, 0))
        if not copies:
            continue
        after = list(hand) + [draw]
        after.remove(off[0])
        if E.xiangting(after, meld_k) != 0:
            continue  # Only live-ready continuations matter; skip costly ukeire.
        next_visible = dict(visible)
        next_visible[draw] = next_visible.get(draw, 0) + 1
        value = V.summary(after, meld_k, state, next_visible)
        if value['shanten'] == 0 and value['waits']:
            paths.append({'draw': draw, 'copies': copies, 'discard': off[0], 'value': value})
    if deadline is not None and monotonic() >= deadline:
        return None
    return paths


def flush_value(paths, unseen_pool, draws):
    if unseen_pool <= 1 or draws <= 1:
        return 0.0
    return sum(p['copies'] / unseen_pool * ready_value(p['value'], unseen_pool - 1, draws - 1)
               for p in paths)


def one_shanten_values(hand, meld_k, state, visible, pool, deadline):
    """Comparable first-draw model for an ordinary one-shanten alternative.

    Enumerate all 27 draws and all legal discards that become live ready. The
    best frozen-ready continuation is chosen separately for each common window.
    """
    values = {h: 0.0 for h in WINDOWS}
    lack = state.get('dingque_suit')
    for draw in range(27):
        if monotonic() >= deadline:
            return None
        copies = max(0, 4 - visible.get(draw, 0))
        if not copies:
            continue
        drawn = hand + [draw]
        if E.xiangting(drawn, meld_k) != 0:
            continue
        next_visible = dict(visible)
        next_visible[draw] = next_visible.get(draw, 0) + 1
        forced = {c for c in drawn if c // 9 == lack}
        next_best = {h: 0.0 for h in WINDOWS}
        for discard in sorted(forced or set(drawn)):
            if monotonic() >= deadline:
                return None
            rest = list(drawn); rest.remove(discard)
            if E.xiangting(rest, meld_k) != 0:
                continue
            value = V.summary(rest, meld_k, state, next_visible)
            for horizon in WINDOWS:
                next_best[horizon] = max(next_best[horizon], ready_value(value, pool - 1, horizon - 1))
        for horizon in WINDOWS:
            values[horizon] += copies / pool * next_best[horizon]
    return None if monotonic() >= deadline else values


def flush_comparison(hand, meld_k, state, options, ready_options, visible, threat, deadline):
    """Admit one-shanten flush options only with robust same-window advantage."""
    remain = state.get('remaining_tiles')
    opponents = D.alive_opponents(state, state.get('my_index', 0))
    if (not isinstance(remain, int) or remain < 18 or threat >= .7
            or own_draw_horizon(state, cap=max(WINDOWS)) < max(WINDOWS)):
        return None
    pool = sum(max(0, 4 - visible.get(c, 0)) for c in range(27))
    if pool < max(WINDOWS) or not ready_options:
        return None
    baseline_shanten = min(o['xiangting_after'] for o in ready_options)
    if baseline_shanten not in (0, 1):
        return None
    potential = []
    for o in options:
        if o['xiangting_after'] != 1:
            continue
        rest = list(hand); rest.remove(o['tile'])
        # A single next draw/discard can remove exactly one off-suit tile.
        suits = [s for s in range(3) if sum(c // 9 != s for c in rest) == 1]
        for suit in suits:
            paths = flush_continuations(rest, meld_k, state, visible, suit, deadline)
            if paths is None:
                return None  # Discard all partial work, not just this candidate.
            values = {h: flush_value(paths, pool, h) for h in WINDOWS}
            if paths:
                lack = state.get('dingque_suits') or {}
                support = [seat for seat in opponents if lack.get(str(seat), lack.get(seat)) == suit]
                potential.append({'tile': o['tile'], 'suit': suit, 'windows': values,
                                  'paths': paths, 'supporting_lack_seats': support})
    if not potential:
        return None
    if baseline_shanten == 1:
        # Compare equally flexible policies on BOTH sides. Keeping the main
        # suit can still take a seven-pairs/non-flush improvement after a draw;
        # restricting only that side to flush draws would bias the comparison.
        for p in potential:
            rest = list(hand); rest.remove(p['tile'])
            p['flush_windows'] = p['windows']
            values = one_shanten_values(rest, meld_k, state, visible, pool, deadline)
            if values is None:
                return None
            p['windows'] = values
    flush_tiles = {p['tile'] for p in potential}
    alternatives = [o for o in ready_options if o['tile'] not in flush_tiles]
    # Keep work bounded. Do not omit an alternative and pretend it was compared.
    if not alternatives or (baseline_shanten == 1 and len(alternatives) > 4):
        return None
    baseline_candidates = {}
    for o in alternatives:
        if baseline_shanten == 0:
            values = {h: ready_value(o['value_info'], pool, h) for h in WINDOWS}
        else:
            rest = list(hand); rest.remove(o['tile'])
            values = one_shanten_values(rest, meld_k, state, visible, pool, deadline)
            if values is None:
                return None
        baseline_candidates[o['tile']] = values
    baseline = {h: max(v[h] for v in baseline_candidates.values()) for h in WINDOWS}
    candidates = [p for p in potential if all(p['windows'][h] > baseline[h] * FLUSH_MARGIN for h in WINDOWS)]
    if monotonic() >= deadline or not candidates:
        return None
    return {'pool': pool, 'baseline': baseline, 'candidates': candidates,
            'baseline_shanten': baseline_shanten, 'baseline_candidates': baseline_candidates,
            'candidate_windows': {**baseline_candidates, **{p['tile']: p['windows'] for p in potential}}}


def _public_meld_value(state, seat):
    """Structural evidence only: no inferred concealed pairs or final hands.

    Four identical visible tiles prove a root. Four distinct, fully described
    pung/kong groups prove all-triplets on any legal win. Fewer groups do not.
    Duplicate/malformed groups never create extra roots or a complete pattern.
    """
    by_seat = state.get('opponent_melds') or {}
    groups = by_seat.get(str(seat), by_seat.get(seat, []))
    groups = groups if isinstance(groups, list) else []
    valid = {}; suits = set(); complete = len(groups) == 4
    for group in groups:
        tiles = group.get('tiles') if isinstance(group, dict) else None
        codes = [tile_code(t) for t in tiles] if isinstance(tiles, list) else []
        suits.update(c // 9 for c in codes if c is not None)
        if len(codes) not in (3, 4) or None in codes or len(set(codes)) != 1:
            complete = False
            continue
        c = codes[0]
        if c in valid:
            complete = False
        valid[c] = max(valid.get(c, 0), len(codes))
    # More than four groups cannot describe a Sichuan hand; decline its value.
    if len(groups) > 4:
        valid = {}; complete = False
    roots = sum(n == 4 for n in valid.values())
    return {'public_roots': roots, 'public_triplet_groups': len(valid),
            'root_factor': 2 ** roots, 'all_triplets_factor': 2 if complete else 1,
            'single_pair_wait': complete, 'public_suits': sorted(suits)}


def loss_pressure(state, my_index, candidates, profiles):
    """Uncalibrated exposure to each active opponent, with hand-value severity.

    This deliberately is not a sum of probabilities or a settlement calculator.
    main_conf is a heuristic evidence weight, not a calibrated flush probability.
    Exposed roots and proven all-triplets scale relative severity. These are
    structural factors, not a room-certified payout, cap or money estimate.
    A single-pair wait gets no extra gold-hook multiplier without room evidence.
    """
    from public_feasibility import inventory_evidence, ron_structure
    structural_evidence = inventory_evidence(state, my_index)
    _, per_seat = D.danger_table(state, my_index, candidates=candidates, per_seat=True)
    public = {seat: _public_meld_value(state, seat)
              for seat in D.alive_opponents(state, my_index)}
    pressure = {}; detail = {}
    for c in candidates:
        entries = {}
        for seat, surface in per_seat.get(c, {}).items():
            p = profiles.get(seat) or {}
            lack = (state.get('dingque_suits') or {}).get(str(seat),
                    (state.get('dingque_suits') or {}).get(seat))
            inferred = dict(p.get('waits') or []).get(c, 0)
            risk = min(1.0, .45 * surface + .55 * min(1.0, 3.2 * inferred))
            if lack in (0, 1, 2) and c // 9 == lack:
                risk = 0.0
            if ron_structure(state, seat, c, my_index, structural_evidence)['can_ron'] is False:
                risk = 0.0
            evidence = dict(public[seat])
            flush_weight = 0.0
            # A stale inference cannot override a contradictory exposed suit.
            flush_possible = all(s == c // 9 for s in evidence['public_suits'])
            if (flush_possible and p.get('main_suit') == c // 9
                    and p.get('main_conf', 0) >= .4):
                flush_weight = min(1.0, max(0.0, p['main_conf']))
            evidence['flush_evidence_weight'] = flush_weight
            evidence['flush_factor'] = 1 + 3 * flush_weight
            evidence['basis'] = 'public_structure_relative_severity_not_payout'
            severity = (evidence['root_factor'] * evidence['all_triplets_factor']
                        * evidence['flush_factor'])
            entries[seat] = {'relative_risk': risk, 'severity': severity,
                             'pressure': risk * severity, 'severity_breakdown': evidence}
        pressure[c] = sum(x['pressure'] for x in entries.values())
        detail[c] = entries
    return pressure, detail

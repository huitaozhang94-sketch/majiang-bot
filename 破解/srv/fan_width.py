"""Public-only bounded discard overlay for the robot; no simulator imports."""
from collections import Counter
from time import monotonic

import defense as D
import infer as I
import decision_value as V
import public_feasibility as PF
from tile_state import tile_code
from training import fast_shanten as S, risk_calibration as Risk
from engine import mj_engine as E


class _Expired(Exception):
    pass


def _seat_map(value):
    if not isinstance(value, dict):
        raise ValueError('missing seat map')
    out = {}
    for key, row in value.items():
        if str(key) not in ('0', '1', '2', '3') or str(key) in out:
            raise ValueError('invalid or duplicate seat')
        out[str(key)] = row
    return out


def _risk(state, code, evidence):
    base = Risk.features(state, code)
    own = state['my_index']
    active = D.alive_opponents(state, own)
    structures = {p: PF.ron_structure(state, p, code, own, evidence) for p in active}
    feasible = sum(x['can_ron'] is not False for x in structures.values()) / max(1, len(active))
    profiles = I.infer_all(state, own)
    confidence = max((profiles[p]['main_conf'] for p in active
                      if p in profiles and profiles[p]['main_suit'] == code // 9), default=0.)
    return base[9], base[10], feasible, confidence


def _merit(hand, melds, lack, unseen, state, check):
    if len(hand) + 3 * melds != 13 or S.xiangting(hand, melds) != 1:
        raise ValueError('one-away hand required')
    fan_total = width_total = reach = 0
    for draw, copies in enumerate(unseen):
        check()
        if not copies or draw // 9 == lack:
            continue
        drawn = hand + [draw]
        if S.xiangting(drawn, melds) >= 1:
            continue
        stock = list(unseen)
        stock[draw] -= 1
        best = (0., 0, 0)
        for discard in sorted(set(drawn)):
            check()
            rest = drawn.copy()
            rest.remove(discard)
            if S.xiangting(rest, melds) != 0:
                continue
            waits = [t for t in range(27) if t // 9 != lack and stock[t]
                     and E.is_hu(rest + [t], melds)]
            if not waits:
                continue
            value = sum(stock[t] * V._winning_value(sorted(rest + [t]), melds, state)['fan'] for t in waits)
            best = max(best, (value, sum(stock[t] for t in waits), len(waits)))
        if best[1]:
            reach += copies
            fan_total += copies * best[0]
            width_total += copies * best[1]
    return fan_total, width_total, reach


def choose(state, baseline, *, deadline=None):
    """Return a code and reason; unknown/inconsistent input keeps baseline."""
    def check():
        if deadline is not None and monotonic() >= deadline:
            raise _Expired()
    def keep(reason):
        return {'tile': baseline, 'changed': False, 'reason': reason}
    try:
        check()
        own = state.get('my_index')
        won = state.get('won_players')
        wall = state.get('remaining_tiles')
        hist = _seat_map(state.get('discards'))
        lacks = _seat_map(state.get('dingque_suits'))
        opponents = _seat_map(state.get('opponent_melds'))
        river = state.get('river')
        if (type(own) is not int or own not in range(4) or not isinstance(won, list)
                or len(set(won)) != len(won) or len(won) > 2
                or any(type(x) is not int or x not in range(4) for x in won) or own in won
                or type(wall) is not int or not 0 <= wall <= 55
                or set(hist) != {'0','1','2','3'} or set(lacks) != {'0','1','2','3'}
                or any(type(x) is not int or x not in range(3) for x in lacks.values())
                or not isinstance(river, list) or any(not isinstance(row, list) for row in hist.values())
                or set(opponents) != {str(i) for i in range(4) if i != own}):
            return keep('incomplete_public_context')
        historic = [tile_code(t) for row in hist.values() for t in row]
        physical = [tile_code(t) for t in river]
        if None in historic or None in physical or Counter(physical) - Counter(historic):
            return keep('inconsistent_river')
        lack = state.get('dingque_suit')
        if type(lack) is not int or lack not in range(3) or lacks[str(own)] != lack:
            return keep('lack_unknown')
        hand_raw = state.get('hand')
        groups = state.get('melds')
        if not isinstance(hand_raw, list) or not isinstance(groups, list):
            return keep('hand_or_melds_unknown')
        hand = [tile_code(t) for t in hand_raw]
        if None in hand or baseline not in hand or len(hand) + 3 * len(groups) != 14:
            return keep('invalid_hand')
        if any(c // 9 == lack for c in hand):
            return keep('not_clear_lack')
        evidence = PF.inventory_evidence(state, own)
        if not evidence['verified']:
            return keep('inventory_unknown')
        if any(any(tile_code(t) // 9 == lack for t in m['tiles']) for m in groups):
            return keep('not_clear_melds')
        unseen = [4 - evidence['counts'].get(c, 0) for c in range(27)]
        if sum(unseen) < wall:
            return keep('inventory_below_wall')
        rest = hand.copy(); rest.remove(baseline)
        if S.xiangting(rest, len(groups)) != 1:
            return keep('native_not_one_away')
        base_risk = _risk(state, baseline, evidence)
        base_merit = _merit(rest, len(groups), lack, unseen, state, check)
        choices = []
        for code in sorted(set(hand)):
            check()
            if code == baseline:
                continue
            rest = hand.copy(); rest.remove(code)
            if S.xiangting(rest, len(groups)) != 1:
                continue
            risk = _risk(state, code, evidence)
            if any(a > b for a, b in zip(risk, base_risk)):
                continue
            score = _merit(rest, len(groups), lack, unseen, state, check)
            if score[0] > base_merit[0] and score[1] >= base_merit[1] and score[2] >= base_merit[2]:
                choices.append((score, code, risk))
        check()
        if not choices:
            return keep('no_qualifying_alternative')
        choices.sort(key=lambda x: (-x[0][0], -x[0][1], -x[0][2], x[1]))
        score, code, risk = choices[0]
        return {'tile': code, 'changed': True, 'reason': 'fan_width_risk_guard',
                'baseline_merit': base_merit, 'candidate_merit': score,
                'baseline_risk': base_risk, 'candidate_risk': risk}
    except _Expired:
        return keep('timeout')
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return keep('incomplete_public_context')

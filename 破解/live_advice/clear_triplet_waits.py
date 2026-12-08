"""Conditional clear-all-pungs continuations from an already live ready hand."""

from collections import Counter

from live_advice.evening_room_scoring import RULES_SHA256


def _triplet_waits(hand, suit):
    if any(c // 9 != suit or n > 3 for c, n in hand.items()):
        return ()
    singles = [c for c, n in hand.items() if n == 1]
    pairs = [c for c, n in hand.items() if n == 2]
    if len(singles) == 1 and not pairs:
        return singles
    if len(pairs) == 2 and not singles:
        return pairs
    return ()


def annotate(body, response, decider, swap):
    analysis = response.get('analysis') or {}
    if (response.get('action_type') != 'discard' or body.get('available') != ['discard']
            or analysis.get('shanten') != 0 or analysis.get('clear_triplet_continuation')):
        return response
    routes = (analysis.get('route_material') or {}).get('candidates') or ()
    suit = next((r['suit'] for r in routes if r['pattern'] == '清对' and r['missing'] == 2), None)
    if suit is None:
        return response
    plan = body.get('manual_plan') or {}
    if not isinstance(plan, dict) or plan.get('mode') not in (None, 'auto', 'flush', 'triplets', 'clear_triplets'):
        return response
    if plan.get('mode') in ('flush', 'clear_triplets') and plan.get('suit') != suit:
        return response
    from public_feasibility import inventory_evidence
    state = decider.RR.bind(body)['state']
    groups = len(state.get('melds') or [])
    if (groups < 2 or state.get('is_my_turn') is not True or state.get('game_over') is not False
            or decider.RR.fingerprint(state.get('room_options') or {}) != RULES_SHA256
            or type(state.get('remaining_tiles')) is not int or state['remaining_tiles'] < 2):
        return response
    discarded = decider.MS._label_code(response.get('tile_label'))
    held = decider.hand_from_state(state)
    public = inventory_evidence(state)
    if discarded not in held or not public['verified']:
        return response
    held.remove(discarded)
    if type(state.get('dingque_suit')) is not int or any(c // 9 == state['dingque_suit'] for c in held):
        return response
    now = decider.V.live_waits(held, groups, state, public['counts'])
    from live_advice.exchange_stock import limits
    bounds = limits(state, swap)
    if not any(bounds.get(c, {}).get('future_access_max', wait['count']) > 0 for c, wait in now.items()):
        return response
    alternatives = []
    for first in range(9 * suit, 9 * suit + 9):
        unseen = 4 - public['counts'].get(first, 0)
        if first in now or bounds.get(first, {}).get('wall_max', unseen) == 0:
            continue
        after_draw = held + [first]
        for drop in sorted(set(held)):
            if drop == first:
                continue
            post = after_draw.copy()
            post.remove(drop)
            waits = []
            for tile in _triplet_waits(Counter(post), suit):
                available = bounds.get(tile, {}).get('future_access_max', 4 - public['counts'].get(tile, 0))
                if available <= (tile == first):
                    continue
                # The present board cannot establish a future last-copy or kong bonus.
                value = decider.V._winning_value(post + [tile], groups, state, winning_tile=tile)
                waits.append(dict(tile=tile, ordinary_ron=min(32, value['fan']),
                                  public_max=available - int(tile == first)))
            if waits:
                alternatives.append(dict(draw=first, discard=drop, waits=sorted(waits, key=lambda w:w['tile'])))
    if not alternatives:
        return response
    # Select one example for the short panel. Public copy limits do not give draw probabilities.
    shown = max(alternatives, key=lambda b:(min(w['ordinary_ron'] for w in b['waits']),
                                            len(b['waits']), sum(w['public_max'] for w in b['waits'])))
    def name(code):
        return decider.A.human(decider.label_of(code))
    future = '、'.join(f"{name(w['tile'])}（接炮{w['ordinary_ron']:g}倍）" for w in shown['waits'])
    line = (f"打{name(discarded)}保留现听。若下次摸{name(shown['draw'])}，可打{name(shown['discard'])}"
            f"转清对，听{future}。届时还要重看牌河和点炮风险。")
    report = dict(reference='after_recommended_discard', ordinary_payout_unit='base_multiplier',
                  examples=alternatives, shown=shown, display_text=line)
    return dict(response, analysis=dict(analysis, clear_triplet_continuation=report,
                                        explanation=(line + '\n' + str(analysis.get('explanation') or ''))[:480]))

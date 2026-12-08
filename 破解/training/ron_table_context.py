"""Public post-discard opportunities when considering declining a legal ron.

The draw/release distribution is a heuristic, conditional on public seating and
a fixed wait for a single rotation. Terminal training labels are separate.
"""
from .public_win_search import _canonical_state
from .terminal_features import PUBLIC_FIELDS

FEATURES = ('cash_now', 'payers', 'wait_unseen', 'own_turns_remaining',
            'expected_wall_copies', 'draw_cash', 'before_draw_release_cash',
            'after_draw_release_cash', 'max_flush_threat', 'locked_out_release_cash')


def describe(observation):
    from live_advice.public_wall import snapshot_wall
    from live_advice.river_horizon import _board_model, _source_weights
    from public_feasibility import inventory_evidence
    from tile_state import tile_code
    import decision_value as V
    import infer
    import room_rules

    raw = observation.get('state') or {}
    menu = set(observation.get('available') or [])
    own = raw.get('my_index')
    winners = raw.get('won_players')
    if (raw.get('game_over') or raw.get('is_my_turn') is not False or type(own) is not int
            or own not in range(4) or not isinstance(winners, list) or own in winners
            or any(type(s) is not int or s not in range(4) for s in winners)
            or len(set(winners)) != len(winners)
            or not menu.intersection(('hu','tang')) or not menu.intersection(('guo','pass'))):
        raise ValueError('active ron/guo choice required')
    public = {k:raw[k] for k in PUBLIC_FIELDS if k in raw}
    river = public.get('river')
    if not river:
        raise ValueError('post-discard public river required')
    offered = public.get('current_tile') or public.get('pending_tile') or river[-1]
    simulated = (raw.get('stage') == 'hu_response' and isinstance(raw.get('opponent_melds'), list)
                 and len(raw['opponent_melds']) == 4 and type(raw.get('pending_source')) is int)
    # Training observations flatten the four physical rivers in seat order.
    # Their explicit current_tile and per-seat histories carry the offer order.
    if tile_code(offered) is None or (offered not in river if simulated else tile_code(offered) != tile_code(river[-1])):
        raise ValueError('current offer must match the public river')
    public['current_tile'] = offered
    s = _canonical_state({'state':public})
    if V.is_rob_kong(s):
        raise ValueError('ordinary ron only')
    s = room_rules.bind(dict(state=s, room=observation.get('room')))['state']
    limit = V.room_limit(s)
    if not limit or limit['zimo_mode'] != 'add_fan':
        raise ValueError('confirmed cap and self-draw mode required')
    if s.get('passed_win_rule') != 'higher_until_draw' and (s.get('room_options') or {}).get('byGuoShouJFKHu') != 1:
        raise ValueError('higher-fan pass rule required')
    me, code = own, tile_code(offered)
    hand = [tile_code(t) for t in s['hand']]
    mk = len(s['melds'])
    if (len(hand) + 3*mk != 13 or None in hand or not V.E.is_hu(hand+[code],mk)
            or not V.legal_suits(hand+[code],s)):
        raise ValueError('verified winning hand required')
    evidence = inventory_evidence(s)
    if not evidence['verified']:
        raise ValueError('invalid physical inventory')
    source = s.get('pending_source')
    owners = [seat for seat in range(4) if (history := s['discards'].get(str(seat), []))
              and tile_code(history[-1]) == code]
    if source is None and len(owners) == 1:
        source = owners[0]
    if type(source) is not int or source not in owners or source == me or source in winners:
        raise ValueError('discarder ambiguous')
    if simulated:
        s['present_seats'] = list(range(4))
    if sorted(s.get('present_seats') or []) != list(range(4)):
        raise ValueError('four seat public snapshot required')
    s['game_over'] = False
    stock = [4 - evidence['counts'].get(c,0) for c in range(27)]
    peers = [p for p in range(4) if p != me]
    live = [p for p in peers if p not in winners]
    if not live:
        raise ValueError('no active payers')
    caps = {p:13 - 3*len(s['opponent_melds'].get(str(p),[])) for p in peers}
    wall = s.get('remaining_tiles')
    if not winners:
        checked = snapshot_wall(s, after_discard=True)
        if not checked:
            raise ValueError('wall cannot be reconciled')
        wall = checked['tiles']
    if type(wall) is not int or not 0 <= wall <= 55:
        raise ValueError('unknown wall')
    frozen_extra = sum(stock) - wall - sum(caps.values())
    if not 0 <= frozen_extra <= len(winners):
        raise ValueError('unseen counts conflict with the size of the wall and concealed hands')
    # Retired seats have identical neutral holding weights. Splitting their
    # extra winning copies equally leaves their aggregate allocation invariant.
    for p in winners:
        caps[p] += frozen_extra / len(winners)
    s['remaining_tiles'] = wall
    profiles = infer.infer_all(s,me)
    if set(profiles) != set(live):
        raise ValueError('active seat information inconsistent')
    holds, _, _, _ = _board_model(s, stock, profiles)
    for p in winners:
        holds[p] = [1.] * 27
    cap = limit['multiplier_cap']
    current = min(cap, V.winning_value(hand+[code],mk,s,winning_tile=code,win_kind='discard_win')['fan'])
    waits = V.live_waits(hand,mk,s,evidence['counts'])
    cash = dict(cash_now=current, payers=len(live), wait_unseen=sum(w['count'] for w in waits.values()),
                own_turns_remaining=0, expected_wall_copies=0., draw_cash=0.,
                before_draw_release_cash=0., after_draw_release_cash=0., locked_out_release_cash=0.,
                max_flush_threat=max((p['main_conf'] * p['tenpai_prob'] for p in profiles.values()
                                      if p['main_suit'] in range(3)), default=0.))
    if not wall:
        return dict(features=cash, waits=sorted(waits), source=source, active=live, wall=0,
                    order=[], pre_draw_higher=[], suspected_flush=[])
    draws,releases = _source_weights(stock, holds, caps, wall, True)
    order = [(source+i)%4 for i in range(1,5) if (source+i)%4 not in winners]
    cash['own_turns_remaining'] = sum(order[i % len(order)] == me for i in range(wall))
    order = order[:wall]
    higher = [c for c,w in waits.items() if min(cap,w['fan']) > current]
    cash['expected_wall_copies'] = wall * sum(draws[c] for c in waits)
    # Earliest eligible event stops this one-rotation branch; passing before
    # own next draw locks equal/lower ron values but does not prevent self-draw.
    survive, reset = 1., False
    for seat in order:
        if seat == me:
            cash['draw_cash'] = survive * sum(draws[c]*min(cap,2*w['fan'])*len(live) for c,w in waits.items())
            survive *= 1 - sum(draws[c] for c in waits)
            reset = True
        else:
            eligible = waits if reset else higher
            probs = releases[seat]
            cash['after_draw_release_cash' if reset else 'before_draw_release_cash'] += (
                survive * sum(probs[c]*min(cap,waits[c]['fan']) for c in eligible))
            if not reset:
                cash['locked_out_release_cash'] += survive * sum(probs[c]*min(cap,w['fan']) for c,w in waits.items() if c not in higher)
            survive *= 1 - sum(probs[c] for c in eligible)
    return dict(features=cash, waits=sorted(waits), source=source, active=live, wall=wall,
                order=order, pre_draw_higher=sorted(higher),
                suspected_flush=[p for p,q in profiles.items() if q['main_suit'] in range(3) and q['main_conf'] >= .5])

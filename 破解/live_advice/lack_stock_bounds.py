"""Integer lower bounds on wall copies from verified lack declarations and discards."""
from live_advice.evening_room_scoring import RULES_SHA256
from live_advice.public_wall import _partition
from srv.room_rules import fingerprint
from srv.tile_state import tile_code


def inspect(body):
    """Use confirmed ordinary own turn; concealed tile identities are never inputs."""
    from public_feasibility import inventory_evidence

    state = body.get('state')
    if (body.get('ruleset') != 'sichuan' or body.get('available') != ['discard']
            or not isinstance(state, dict) or state.get('stage') not in (None, 'discard')
            or any(state.get(k) and state[k] != ['discard'] for k in ('pending_actions','pending','actions'))):
        return None
    options = state.get('room_options')
    winners = state.get('won_players')
    me = state.get('my_index')
    if (not isinstance(options,dict) or fingerprint(options) != RULES_SHA256
            or type(me) is not int or me not in range(4)
            or not isinstance(winners,list) or len(winners)>2
            or any(type(p) is not int or p not in range(4) for p in winners)
            or len(set(winners)) != len(winners) or me in winners):
        return None
    if state.get('current_player') is not None and state['current_player'] != me:
        return None
    verified = _partition(state)
    if not verified:
        return None
    public = inventory_evidence(state)
    if not public['verified']:
        return None
    looks = state.get('dingque_suits')
    if not isinstance(looks,dict) or len(looks)!=4:
        return None
    suits = {p:looks.get(str(p),looks.get(p)) for p in range(4)}
    if any(type(s) is not int or s not in range(3) for s in suits.values()) or suits[me]!=state.get('dingque_suit'):
        return None
    hands, excluded = {}, {}
    for p in range(4):
        groups = state['melds'] if p==me else state['opponent_melds'].get(str(p),state['opponent_melds'].get(p,[]))
        if any(tile_code(g['tiles'][0])//9==suits[p] for g in groups):
            return None
        if p==me:
            continue
        hands[p] = 13-3*len(groups)+int(p in winners)
        history = state['discards'].get(str(p),state['discards'].get(p,[]))
        has_kong = any(len(g['tiles'])==4 for g in groups)
        if p in winners:
            excluded[p] = (suits[p], 'won')
        elif not has_kong and any(tile_code(t)//9!=suits[p] for t in history):
            # Once a normal discard proves the lack was cleared, any subsequent
            # missing tile drawn must be discarded before another seat's turn.
            # A replacement-draw chain is left unknown unless already won.
            excluded[p] = (suits[p], 'cleared_without_kong')
    wall_upper = verified['tiles']
    wall_lower = max(0,wall_upper-len(winners))
    if wall_upper < 0:
        return None
    rows = {}
    for code in range(27):
        seen = public['counts'].get(code,0)
        unseen = 4-seen
        suit = code//9
        possible = [p for p in hands if p not in excluded or excluded[p][0]!=suit]
        min_wall = max(0,unseen-sum(hands[p] for p in possible))
        max_wall = min(wall_upper,unseen)
        if min_wall > max_wall:
            return None
        rows[code] = dict(min_wall=min_wall,max_wall=max_wall,unseen=unseen,
                          excluded={p:why for p,(s,why) in excluded.items() if s==suit})
    if sum(r['min_wall'] for r in rows.values())>wall_upper:
        return None
    return dict(wall_range=(wall_lower,wall_upper),tiles=rows)

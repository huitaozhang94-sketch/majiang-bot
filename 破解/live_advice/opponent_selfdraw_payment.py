"""Minimum ordinary self-draw payment to one active opponent with four public sets."""
from functools import lru_cache

from live_advice.evening_room_scoring import PROFILE, RULES_SHA256
from live_advice.public_wall import snapshot_wall
from live_advice.single_wait_payment import _seat
from srv.tile_state import tile_code, visible_counts


def _visible_sets(state, seat):
    groups=_seat(state['opponent_melds'],seat)
    sizes=state.get('hand_sizes')
    if not isinstance(groups,list) or len(groups)!=4:
        return None
    if sizes is not None and (type(_seat(sizes,seat)) is not int or _seat(sizes,seat)!=1):
        return None
    tiles,kinds=[],[]
    for g in groups:
        group=tuple(tile_code(t) for t in g['tiles'])
        source=g.get('from_who')
        if type(source) is not int or source not in range(4):
            return None
        code=group[0]
        if source!=seat and code not in [tile_code(t) for t in _seat(state['discards'],source) or []]:
            return None
        if len(group)==3:
            if source==seat or g.get('concealed') or g.get('gang_kind'):
                return None
            kind='peng'
        else:
            # Native gang/from_who=self denotes a concealed kong. An added
            # kong keeps the original pung source. Reject conflicting metadata.
            expected='an' if source==seat else 'open'
            explicit=g.get('gang_kind') or g.get('kind') or {
                'angang':'an','an_gang':'an','minggang':'ming','ming_gang':'ming',
                'bugang':'bu','bu_gang':'bu'}.get(str(g.get('type')).lower())
            if explicit is not None and (explicit not in ('an','bu','ming') or (explicit=='an')!=(expected=='an')):
                return None
            if 'concealed' in g and g['concealed'] is not (expected=='an'):
                return None
            kind='an' if expected=='an' else 'ming'
        kinds.append(kind)
        tiles.append(group)
    return tuple(tiles),tuple(kinds)


@lru_cache(maxsize=2048)
def _price(engine, groups, kinds, eyes, scored_options, clear_factor):
    options=dict(scored_options)
    score=engine.calc_fan([eyes,eyes],4,open_melds=groups,declared_meld_kinds=kinds,
                          context={'winning_tile':eyes},room_options=options,
                          clear_duidui_multiplier=clear_factor)
    if not score.get('decomp') or '金钩钓' not in score['types']:
        raise ValueError('public groups do not form a legal gold hook')
    # This exact profile has ordinary self-draw +1 fan and caps each payer at 32.
    return min(32,2*score['fan'])


def _wall(state):
    won=state.get('won_players')
    me=state.get('my_index')
    if (not isinstance(won,list) or len(won)>=3 or me in won
            or any(type(w) is not int or w not in range(4) for w in won) or len(set(won))!=len(won)):
        return None
    # Use the public reconciler to check all four players' melds, river vs
    # discard history, own hand size, and the four-copy limit. A retired seat
    # may retain an extra winning tile outside the public inventory.
    physical=snapshot_wall(dict(state,won_players=[])) if won else snapshot_wall(state)
    if not physical:
        return None
    if not won:
        return physical['tiles']
    remaining=state.get('remaining_tiles')
    if type(remaining) is int and physical['tiles']-len(won)<=remaining<=physical['tiles']:
        return remaining
    return None


def annotate(body,response,C):
    if (body.get('ruleset')!='sichuan' or body.get('available')!=['discard']
            or response.get('action_type')!='discard'):
        return response
    try:
        raw=body.get('state') or {}
        exposed=raw.get('opponent_melds')
        if not isinstance(exposed,dict) or not any(isinstance(g,list) and len(g)==4 for g in exposed.values()):
            return response
        state=C.RR.bind(body)['state']
        me=state['my_index']
        options=state['room_options']
        cap=C.V.room_limit(state)
        room=body.get('room') or state.get('room_number')
        if (type(room) not in (int,str) or str(room).strip() in ('','--','0')
                or state.get('room_number') and str(state['room_number'])!=str(room)
                or state.get(C.RR.KEY)!=PROFILE or C.RR.fingerprint(options)!=RULES_SHA256
                or C.RR.clear_multiplier(state)!=16 or not cap
                or cap['multiplier_cap']!=32 or cap['zimo_mode']!='add_fan'
                or state.get('stage','discard')!='discard' or type(state.get('current_player',me)) is not int
                or state.get('current_player',me)!=me
                or any(state.get(k) not in (None,[],['discard']) for k in ('pending','pending_actions','actions'))
                or any(state.get(k) for k in ('pending_kind','pending_tile','current_tile','win_offer','rob_kong','qiang_gang'))):
            return response
        wall=_wall(state)
        if not wall or wall<=1:
            return response
        lacks=[_seat(state.get('dingque_suits'),p) for p in range(4)]
        if any(type(s) is not int or s not in range(3) for s in lacks) or lacks[me]!=state.get('dingque_suit'):
            return response
        own=C.hand_from_state(state)
        played=next((c for c in own if C.label_of(c)==response.get('tile_label')),None)
        if played is None or (any(c//9==lacks[me] for c in own) and played//9!=lacks[me]):
            return response
        seen=visible_counts(state)
        rows=[]
        scored_options=tuple(sorted(options.items()))
        for seat in range(4):
            if seat==me or seat in state['won_players']:
                continue
            valid=_visible_sets(state,seat)
            if not valid:
                continue
            groups,kinds=valid
            if any(g[0]//9==lacks[seat] for g in groups):
                continue
            # One concealed copy plus one drawn copy are both required.
            eyes=[c for c in range(27) if c//9!=lacks[seat] and seen.get(c,0)<=2]
            if not eyes:
                continue
            amounts=[_price(C.E,groups,kinds,c,scored_options,16) for c in eyes]
            rows.append(dict(seat=seat,minimum_multiplier=min(amounts),
                             eligible_pair_types=len(eyes),declared_kongs=sum(len(g)==4 for g in groups)))
        if not rows:
            return response
        display=('对手已亮四组牌。若随后普通自摸时本家仍须付款，'
                 +'，'.join(f'P{r["seat"]}自摸至少付{r["minimum_multiplier"]}倍底分' for r in rows)+'。')
        report=dict(condition='ordinary_self_draw_while_hero_still_pays',unit='base_multiplier',
                    opponents=rows,display_text=display)
        a=response.get('analysis') or {}
        if a.get('opponent_selfdraw_payment')==report:
            return response
        return dict(response,analysis=dict(a,opponent_selfdraw_payment=report,
                    explanation=(str(a.get('explanation') or '')+'\n'+display).strip()))
    except (ArithmeticError,AttributeError,KeyError,IndexError,TypeError,ValueError):
        return response

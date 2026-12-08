"""Display the payable ron multiplier when four declared groups leave only the eyes."""
from math import isfinite

from live_advice.evening_room_scoring import PROFILE, RULES_SHA256
from live_advice.public_wall import snapshot_wall
from srv.tile_state import tile_code, visible_counts


def _seat(mapping, seat):
    if isinstance(mapping, list):
        return mapping[seat] if len(mapping) == 4 else None
    if isinstance(mapping, dict):
        return mapping.get(str(seat), mapping.get(seat))
    return None


def _price(state, seat, code, lacks, C):
    groups = _seat(state['opponent_melds'], seat) or []
    if len(groups) != 4:
        return None
    sizes = state.get('hand_sizes')
    if sizes is not None:
        size = _seat(sizes, seat)
        if type(size) is not int or size != 1:
            return None
    tiles = [[tile_code(t) for t in g['tiles']] for g in groups]
    types = {code, *(g[0] for g in tiles)}
    if len(types) != 5 or any(t // 9 == lacks[seat] for t in types):
        return None
    ranks = {t % 9 + 1 for t in types}
    if ranks <= {1, 9} or ranks <= {2, 5, 8}:
        return None
    kinds = []
    for g, members in zip(groups, tiles):
        source = g.get('from_who')
        if source is not None and (type(source) is not int or source not in range(4)):
            return None
        if len(members) == 3:
            if source == seat or g.get('concealed') is True:
                return None
            kinds.append('peng')
            continue
        kind = g.get('gang_kind') or g.get('kind')
        if kind is None:
            kind = {'angang':'an','an_gang':'an','minggang':'ming','ming_gang':'ming',
                    'bugang':'bu','bu_gang':'bu'}.get(g.get('type'))
        if kind in ('an','bu','ming'):
            if source is not None and ((kind == 'an') != (source == seat)):
                return None
        elif kind is None and source is not None:
            kind = 'an' if source == seat else 'ming'
        else:
            return None
        if 'concealed' in g and g['concealed'] is not (kind == 'an'):
            return None
        kinds.append(kind)
    # A legal ron must pair this discard with the receiver's concealed copy.
    # At most two of these tiles were exposed before this discard, so the
    # room's fourth-public-copy winning bonus cannot apply.
    score = C.E.calc_fan([code, code], 4, open_melds=tiles, declared_meld_kinds=kinds,
                         room_options=state['room_options'], clear_duidui_multiplier=16,
                         context={'winning_tile':code})
    if '金钩钓' not in score['types'] or not score.get('decomp'):
        return None
    multiplier = min(score['fan'], 32)
    locks = state.get('passed_win_values')
    if locks is not None:
        if not isinstance(locks, list) or len(locks) != 4:
            return None
        threshold = locks[seat]
        if threshold is not None and (type(threshold) not in (int,float)
                or not isfinite(threshold) or threshold < 0 or multiplier <= threshold):
            return None
    return dict(seat=seat, multiplier=multiplier, pattern=score['name'])


def annotate(body, response, C):
    """Fail closed on ambiguous settlements; preserve the upstream action in every case."""
    if (body.get('ruleset') != 'sichuan' or body.get('available') != ['discard']
            or response.get('action_type') != 'discard'):
        return response
    try:
        state = body.get('state') or {}
        groups = state.get('opponent_melds')
        me = state.get('my_index')
        if (not isinstance(groups, dict) or not any(isinstance(v, list) and len(v) == 4
                and str(k) != str(me) for k,v in groups.items())):
            return response
        state = C.RR.bind(body)['state']
        if (state.get(C.RR.KEY) != PROFILE or C.RR.fingerprint(state.get('room_options')) != RULES_SHA256
                or C.RR.clear_multiplier(state) != 16 or state.get('stage','discard') != 'discard'
                or state.get('current_player',me) != me or state.get('is_my_turn') is not True
                or any(state.get(k) not in (None, [], ['discard']) for k in ('pending_actions','pending','actions'))
                or any(state.get(k) for k in ('pending_tile','current_tile','pending_kind','win_offer','rob_kong',
                                              'qiang_gang','last_kong','replacement_draw','gang_shang','haidi'))
                or any((state.get('rule_context') or {}).get(k) for k in ('current_draw','last_kong','gang_shang','haidi'))
                or any(len(g['tiles']) == 4 for g in state['melds'])):
            return response
        # Includes exact seat/hand counts, valid pungs/kongs and river/history
        # conservation. With a retired seat, omitted winning tiles can obscure
        # the last-wall bonus and concealed inventory; wait for a verified board.
        wall = snapshot_wall(state)
        if not wall or wall['tiles'] <= 0:
            return response
        hand = C.hand_from_state(state)
        code = next((c for c in hand if C.label_of(c) == response.get('tile_label')), None)
        lacks = [_seat(state.get('dingque_suits'), s) for s in range(4)]
        if (code is None or any(type(s) is not int or s not in range(3) for s in lacks)
                or lacks[me] != state.get('dingque_suit')
                or (any(c // 9 == lacks[me] for c in hand) and code // 9 != lacks[me])
                or visible_counts(state).get(code,0) >= 4):
            return response
        rows = [r for seat in range(4) if seat != me and (r := _price(state,seat,code,lacks,C))]
        if not rows:
            return response
        text = ('若对手单吊%s且可接炮，本家付给该家的胡牌款为%s。' %
                (C.A.human(response['tile_label']),
                 '、'.join('P%d %d倍底分' % (r['seat'],r['multiplier']) for r in rows)))
        old = response.get('analysis') or {}
        prior = str(old.get('explanation') or '')[:max(0,479-len(text))]
        review = dict(tile=response['tile_label'], unit='base_multiplier', opponents=rows,
                      condition='holds_matching_single_and_may_ron', display_text=text)
        if old.get('single_wait_payment') == review:
            return response
        return dict(response,analysis=dict(old,single_wait_payment=review,
                    explanation=(prior+'\n'+text).strip()))
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return response

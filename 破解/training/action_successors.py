"""Public shape projections for training, never a sampled future draw/EV.

Peng includes every required legal follow-up discard. Kong leaves a
13-equivalent pre-replacement hand; added-kong projection is conditional on
no rob-kong. Actual terminal labels must still simulate both consequences.
"""
import copy
from pathlib import Path
import sys
from .terminal_features import PUBLIC_FIELDS,FORBIDDEN
from .public_win_search import _canonical_state


def helpers():
    for directory in ('engine','srv'):
        path=str(Path(__file__).resolve().parents[1]/directory)
        if path not in sys.path:sys.path.insert(0,path)
    import public_feasibility as P
    from tile_state import tile_code
    return P,tile_code


def public_state(observation):
    if not isinstance(observation,dict) or not isinstance(observation.get('state'),dict):
        raise ValueError('public observation required')
    raw=observation['state']
    if FORBIDDEN & (set(raw)|set(observation)):raise ValueError('non-public candidate input')
    P,code=helpers();s={k:copy.deepcopy(raw[k]) for k in PUBLIC_FIELDS if k in raw}
    current,pending=s.get('current_tile'),s.get('pending_tile')
    if current is None:s['current_tile']=pending
    elif pending is not None and code(current)!=code(pending):raise ValueError('conflicting offered tile')
    s=_canonical_state({'state':s});own=s.get('my_index')
    won={p.get('seat',p.get('index')) if isinstance(p,dict) else p for p in s.get('won_players') or []}
    if type(own) is not int or own not in range(4) or own in won or raw.get('game_over'):
        raise ValueError('active own seat required')
    if type(s.get('dingque_suit')) is not int or s['dingque_suit'] not in range(3):
        raise ValueError('explicit own lack required')
    evidence=P.inventory_evidence(s,own)
    if not evidence['verified']:raise ValueError('verified public physical inventory required')
    return s,evidence


def tile(code):return {'suit':code//9,'rank':code%9+1}


def discard(s,code):
    result=copy.deepcopy(s);_,to_code=helpers();hand=[to_code(t) for t in s['hand']]
    hand.remove(code);result['hand']=[tile(t) for t in sorted(hand)]
    result['river'].append(tile(code));result['discards'].setdefault(str(s['my_index']),[]).append(tile(code))
    return result


def project(observation,action):
    s,evidence=public_state(observation);P,to_code=helpers();own=s['my_index']
    available={str(a).lower().replace('pass','guo') for a in observation.get('available') or []}
    if available & {'hu','zimo','tang'}:raise ValueError('offered win is outside this training projection')
    if not isinstance(action,dict):raise ValueError('explicit candidate action required')
    kind=action.get('type');code=action.get('tile');gang_kind=action.get('kind')
    expected={'type'} if kind=='guo' else {'type','tile','kind'} if kind=='gang' else {'type','tile'}
    if set(action)!=expected or kind not in ('discard','peng','gang','guo') or kind not in available:
        raise ValueError('legal offered candidate required')
    hand=[to_code(t) for t in s['hand']];mk=len(s.get('melds') or []);total=len(hand)+3*mk
    if kind!='guo' and (type(code) is not int or code not in range(27) or code not in hand):
        raise ValueError('candidate tile must be in own hand')
    after=copy.deepcopy(s)
    if kind=='discard':
        forced={t for t in hand if t//9==s['dingque_suit']}
        if total!=14 or s.get('is_my_turn') is not True or (forced and code not in forced):
            raise ValueError('legal own-turn discard required')
        after=discard(s,code)
    elif kind=='guo':
        source=s.get('pending_source')
        if (total!=13 or s.get('is_my_turn') is not False or not available & {'peng','gang'}
            or to_code(s.get('pending_tile')) is None or type(source) is not int
            or source not in range(4) or source==own):
            raise ValueError('complete meld-response pass required')
    else:
        response=kind=='peng' or gang_kind=='ming'
        if response:
            source=s.get('pending_source')
            if (total!=13 or s.get('is_my_turn') is not False or to_code(s.get('pending_tile'))!=code
                or type(source) is not int or source not in range(4) or source==own
                or code//9==s['dingque_suit'] or hand.count(code)<(2 if kind=='peng' else 3)):
                raise ValueError('complete legal claim source required')
            if gang_kind=='ming' and any(t//9==s['dingque_suit'] for t in hand):
                raise ValueError('uncertified kong while clearing lack')
            n=2 if kind=='peng' else 3
            for _ in range(n):hand.remove(code)
            matches=[i for i,t in enumerate(after['river']) if to_code(t)==code]
            if not matches:raise ValueError('claim tile missing from unclaimed river')
            del after['river'][matches[-1]]
            meld={'type':kind,'tiles':[tile(code)]*(n+1),'from_who':source,
                'kind':'peng' if kind=='peng' else 'ming','concealed':False}
            after['melds'].append(meld)
        else:
            if (kind!='gang' or gang_kind not in ('an','bu') or total!=14
                or s.get('is_my_turn') is not True or s.get('has_drawn') is not True
                or any(t//9==s['dingque_suit'] for t in hand)):
                raise ValueError('legal drawn own-turn kong required')
            if gang_kind=='an':
                if hand.count(code)!=4:raise ValueError('four concealed copies required')
                for _ in range(4):hand.remove(code)
                after['melds'].append({'type':'gang','tiles':[tile(code)]*4,'kind':'an',
                    'from_who':own,'concealed':True})
            else:
                matches=[m for m in after['melds'] if len(m['tiles'])==3 and all(to_code(t)==code for t in m['tiles'])]
                if len(matches)!=1:raise ValueError('unique existing peng required')
                hand.remove(code);matches[0].update(type='gang',tiles=[tile(code)]*4,kind='bu',concealed=False)
        after['hand']=[tile(t) for t in sorted(hand)]
        after['meld_kinds']=[m.get('kind','unknown') for m in after['melds']]
    after['is_my_turn']=kind=='peng';after['has_drawn']=False
    for name in ('drawn_tile','rule_context','pending_tile','current_tile','pending_source','pending_kind'):
        after.pop(name,None)
    post_claim=copy.deepcopy(after)
    if kind=='peng':
        forced={t for t in hand if t//9==s['dingque_suit']}
        branches=[{'followup_discard':c,'state':discard(after,c)} for c in sorted(forced or set(hand))]
    else:branches=[{'followup_discard':None,'state':after}]
    for branch in branches:
        state=branch['state'];state['is_my_turn']=False;state['has_drawn']=False
        for name in ('drawn_tile','rule_context','pending_tile','current_tile','pending_source','pending_kind'):
            state.pop(name,None)
        check=P.inventory_evidence(state,own)
        if not check['verified'] or check['counts']!=evidence['counts']:
            raise ValueError('candidate projection changed physical inventory')
        if len(state['hand'])+3*len(state['melds'])!=13:raise ValueError('13-equivalent successor required')
    return {'action':copy.deepcopy(action),'state_after_claim':post_claim,'branches':branches,
        'replacement_draw_not_sampled':kind=='gang','conditional_on_no_rob_kong':kind=='gang' and gang_kind=='bu',
        'inventory_preserved':True,'scope':'public conditional shape projection; no future draw, hidden-world or net-value claim'}

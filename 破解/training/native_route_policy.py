"""Offline full-route policy: only the selected hero receives a fixed plan.

Candidates use public own tiles and declared lack/melds only. This module does
not choose a route by outcomes, decline a win, or change a live client's plan.
"""
from collections import Counter
import copy
import json
from . import recorded_native_profile as BASE
N=BASE.N
FORBIDDEN={'hands','wall','ledger','hidden_hands','future_draws','outcome','oracle'}


def code(tile):
    suit=tile.get('suit');rank=tile.get('rank');suit={'wan':0,'tong':1,'tiao':2}.get(suit,suit)
    if type(suit) is not int or suit not in range(3) or type(rank) is not int or rank not in range(1,10):raise ValueError('known public tile required')
    return suit*9+rank-1


def candidate_routes(obs):
    if not isinstance(obs,dict) or not isinstance(obs.get('state'),dict) or FORBIDDEN&(set(obs)|set(obs['state'])):
        raise ValueError('public observation only')
    state=N._canonical_state(obs);own=state.get('my_index');lack=state.get('dingque_suit')
    if type(own) is not int or own not in range(4) or type(lack) is not int or lack not in range(3):raise ValueError('known actor and lack required')
    hand=[code(t) for t in state['hand']];melds=state.get('melds') or [];groups=[]
    for m in melds:
        group=[code(t) for t in m['tiles']]
        if len(group) not in (3,4) or len(set(group))!=1:raise ValueError('Sichuan public pung/kong groups required')
        groups.append(group)
    counts=Counter(hand+[t for group in groups for t in group])
    if len(hand)+3*len(groups) not in (13,14) or any(n>4 for n in counts.values()):raise ValueError('complete physical own hand required')
    routes=[{'mode':'auto','suit':None}]
    if set(obs.get('available') or [])&{'hu','zimo','tang'}:return routes
    for suit in range(3):
        if suit!=lack and any(c//9==suit for c in counts) and all(group[0]//9==suit for group in groups):routes.append({'mode':'flush','suit':suit})
    if not groups:routes.append({'mode':'seven_pairs','suit':None})
    return routes


class NativeRoutePolicy(BASE.RecordedNativePolicy):
    def __init__(self,name):
        super().__init__(name);self.hero=None;self.route={'mode':'auto','suit':None};self.scope_id=None

    def configure(self,hero,route,scope_id):
        if type(hero) is not int or hero not in range(4) or not isinstance(route,dict) or set(route)!={'mode','suit'}:
            raise ValueError('explicit hero and fixed route required')
        mode=route['mode'];suit=route['suit']
        if mode not in ('auto','flush','seven_pairs') or (mode=='flush' and (type(suit) is not int or suit not in range(3))) or (mode!='flush' and suit is not None):
            raise ValueError('supported canonical route required')
        if not isinstance(scope_id,str) or not scope_id.strip():raise ValueError('explicit offline hand scope required')
        self.hero=hero;self.route=copy.deepcopy(route);self.scope_id=scope_id

    def __call__(self,obs,legal):
        if obs['state'].get('my_index')!=self.hero or self.route['mode']=='auto':return super().__call__(obs,legal)
        plan=dict(copy.deepcopy(self.route),generation=1,scope_id=self.scope_id)
        body=dict(copy.deepcopy(BASE.CONTROLS),manual_plan=plan,state=N._canonical_state(obs),
            available=obs['available'],room=obs.get('room'),diagnostic=True)
        self.p.stdin.write(json.dumps(body)+'\n');self.p.stdin.flush();line=self.p.stdout.readline()
        if not line:raise ValueError('fixed-route Native worker stopped')
        reply=json.loads(line)
        if 'error' in reply:raise ValueError(reply['error'])
        response=reply['response'];echo=(response.get('analysis') or {}).get('manual_plan') or {}
        if echo.get('status')!='active' or any(echo.get(k)!=v for k,v in plan.items()):raise ValueError('fixed route blocked or not echoed: '+str(echo))
        self.last_response=response;return N.map_live_action(response,legal)

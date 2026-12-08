"""Public-only action features for relative complete-continuation returns.

Uniform stock calculations below are features, not asserted live probabilities.
Simulator win_offer, actual walls, concealed opponents and outcomes are excluded.
"""
from collections import Counter
import copy
import math
from pathlib import Path
import sys
from . import payout_risk as P
from .public_win_search import _canonical_state

READY_NAMES=['live_copies_div108','wait_types_div27','pool_wait_fraction',
    'mean_pattern_div32','minimum_pattern_div32','maximum_pattern_div32',
    'mean_capped_selfdraw_div32','uniform_four_draw_hit','uniform_four_draw_income_div96',
    'sequence_companion_support','wait_peer_lack_fraction','wait_peer_main_confidence',
    'future_ron_local_capacity_fraction','pair_units_div7','own_melds_div4','own_quads_div4']
CONTEXT_NAMES=['interaction_bias','active_opponents_div3','remaining_div55','own_draw_horizon_div55',
    'maximum_peer_threat','maximum_peer_quads_div4','cap32_known','selfdraw_add_fan_known',
    'pass_rule_none','pass_rule_until_draw','pass_rule_higher','pass_rule_unknown',
    'passed_value_div32','offer_known_pattern_div32','offered_tile_present','rob_kong_offer']
COMMON_NAMES=['ready_'+n for n in READY_NAMES]+['context_'+n for n in CONTEXT_NAMES]
FEATURE_NAMES=['bias']+['discard_risk_'+n for n in P.FEATURE_NAMES]+COMMON_NAMES+['ron_sign_'+n for n in COMMON_NAMES]
PUBLIC_FIELDS=('hand','melds','meld_kinds','opponent_melds','opponent_meld_kinds','discards','river',
    'my_index','is_my_turn','turn_counts','remaining_tiles','dingque','dingque_suit','dingque_suits',
    'won_players','present_seats','room_options','current_tile','pending_tile','pending_source',
    'pending_kind','has_drawn','drawn_tile','rule_context','round_number','passed_win_rule','passed_win_value')
FORBIDDEN={'hands','wall','hidden_hands','future_draws','outcome','oracle','labels','future_net','terminal_score'}


def future_local_capacity(code,counts,meld_count,lack_matches):
    """Necessary local capacity if ONE FUTURE unseen copy is offered.

    Unlike current-discard exclusions, consume that future copy before counting
    possible matching concealed companions. A value of1 does not establish Hu.
    """
    if lack_matches:return 0.
    unseen=max(0,4-counts.get(code,0))
    if unseen<=0:return 0.
    if unseen>=2:return 1.  # A matching pair remains physically possible.
    if meld_count>=4:return 0.
    rank=code%9
    for start in range(max(0,rank-2),min(6,rank)+1):
        others=[code//9*9+r for r in range(start,start+3) if r!=rank]
        if all(counts.get(t,0)<4 for t in others):return 1.
    return 0.


def features(observation,action):
    if not isinstance(observation,dict) or not isinstance(observation.get('state'),dict):
        raise ValueError('public observation required')
    raw=observation['state']
    if FORBIDDEN & (set(raw)|set(observation)):raise ValueError('non-public model input')
    if raw.get('game_over') or raw.get('my_index') in (raw.get('won_players') or []):
        raise ValueError('active public root required')
    for directory in ('engine','srv'):
        folder=str(Path(__file__).resolve().parents[1]/directory)
        if folder not in sys.path:sys.path.insert(0,folder)
    import decision_value as V
    import strategy_value as S
    import defense as D
    import infer as I
    import public_feasibility as PF
    import room_rules as RR
    from tile_state import tile_code
    public={k:copy.deepcopy(raw[k]) for k in PUBLIC_FIELDS if k in raw}
    current,pending=public.get('current_tile'),public.get('pending_tile')
    if current is None:public['current_tile']=pending
    elif pending is not None and tile_code(current)!=tile_code(pending):
        raise ValueError('conflicting public offered tiles')
    state=_canonical_state({'state':public})
    state=RR.bind({'state':state,'room':observation.get('room')})['state']
    hand=[tile_code(t) for t in state.get('hand',[])];mk=len(state.get('melds',[]));own=state.get('my_index')
    if None in hand or type(own) is not int or own not in range(4) or not V.legal_suits(hand,state):
        raise ValueError('valid own hand required')
    evidence=PF.inventory_evidence(state,own)
    if not evidence['verified']:raise ValueError('verified public physical inventory required')
    kind=action.get('type');available={('guo' if str(a).lower()=='pass' else str(a).lower()) for a in observation.get('available') or []}
    sign=0.;risk=[0.]*len(P.FEATURE_NAMES);offer=0.
    snapshot=copy.deepcopy(state)
    if kind=='discard':
        code=action.get('tile')
        if ('discard' not in available or type(code) is not int or code not in hand
                or len(hand)+3*mk!=14 or state.get('is_my_turn') is not True):
            raise ValueError('legal pre-discard public state required')
        risk=P.public_features(state,code)['x']
        hand.remove(code);snapshot['hand']=[V.tile(t) for t in hand]
        snapshot['river'].append(V.tile(code));snapshot['discards'].setdefault(str(own),[]).append(V.tile(code))
        snapshot['has_drawn']=False;snapshot['is_my_turn']=False
        snapshot.pop('drawn_tile',None);snapshot.pop('rule_context',None)
    elif kind in ('hu','guo'):
        offered=tile_code(state.get('pending_tile'))
        if (not {'hu','guo'}<=available or len(hand)+3*mk!=13 or offered is None
                or not V.E.is_hu(hand+[offered],mk) or not V.legal_suits(hand+[offered],state)):
            raise ValueError('legal ron accept/pass public state required')
        sign=1. if kind=='hu' else -1.
        offer=V.winning_value(hand+[offered],mk,state,winning_tile=offered,
            win_kind='rob_kong' if V.is_rob_kong(state) else 'discard_win')['fan']
        if V.is_rob_kong(state):
            source=state.get('pending_source')
            matches=[m for m in (snapshot.get('opponent_melds') or {}).get(str(source),[])
                     if len(m.get('tiles',[]))==3 and all(tile_code(t)==offered for t in m['tiles'])]
            if len(matches)!=1:raise ValueError('complete public added-kong source required')
            # The announced fourth copy is already known. Acceptance puts it
            # in the source river; pass completes its exposed added kong.
            if kind=='hu':snapshot['river'].append(V.tile(offered))
            else:matches[0].update(type='gang',tiles=matches[0]['tiles']+[V.tile(offered)],kind='bu',concealed=False)
    else:raise ValueError('ready discard or ron accept/pass only')
    visible=PF.inventory_evidence(snapshot,own)['counts']
    value=V.summary(hand,mk,snapshot,visible);waits=value['waits']
    if kind=='discard' and (value['shanten']!=0 or not waits):raise ValueError('live-ready discard required')
    active=D.alive_opponents(snapshot,own);profiles=I.infer_all(snapshot,own)
    outs=sum(w['count'] for w in waits.values());pool=sum(max(0,4-visible.get(t,0)) for t in range(27))
    mean=lambda f:sum(w['count']*f(c,w) for c,w in waits.items())/outs if outs else 0.
    pattern=lambda c,w:min(32,w['fan'])/32
    horizon=S.own_draw_horizon(snapshot,own,cap=4)
    miss=1.
    for n in range(min(horizon,pool)):
        miss*=max(0,pool-outs-n)/(pool-n)
    def support(code):
        rank=code%9;result=0
        for start in range(max(0,rank-2),min(6,rank)+1):
            a,b=[code//9*9+r for r in range(start,start+3) if r!=rank]
            result+=max(0,4-visible.get(a,0))*max(0,4-visible.get(b,0))
        return result/48
    def peer_average(code,f):return sum(f(p,profiles.get(p,{})) for p in active)/max(1,len(active))
    ready=[outs/108,len(waits)/27,outs/max(1,pool),mean(pattern),
        min((pattern(c,w) for c,w in waits.items()),default=0.),
        max((pattern(c,w) for c,w in waits.items()),default=0.),
        mean(lambda c,w:min(32,2*w['fan'])/32),1-miss,
        S.ready_value(value,pool,horizon,exit_credit=0.)*2*len(active)/96,
        mean(lambda c,w:support(c)),
        mean(lambda c,w:peer_average(c,lambda p,q:float(q.get('dingque')==c//9))),
        mean(lambda c,w:max((q.get('main_conf',0.) for q in profiles.values() if q.get('main_suit')==c//9),default=0.)),
        mean(lambda c,w:peer_average(c,lambda p,q:future_local_capacity(c,visible,q.get('n_melds',0),q.get('dingque')==c//9))),
        sum(n//2 for n in Counter(hand).values())/7,mk/4,
        sum(len(m.get('tiles',[]))==4 for m in snapshot.get('melds',[]))/4]
    limit=V.room_limit(snapshot);mode=state.get('passed_win_rule');remaining=state.get('remaining_tiles')
    if type(remaining) is not int or remaining<0:raise ValueError('known public wall size required')
    passed=state.get('passed_win_value')
    if passed is None:passed=0
    if type(passed) not in (int,float) or not math.isfinite(passed) or passed<0:raise ValueError('invalid public passed value')
    context=[1.,len(active)/3,min(55,remaining)/55,S.own_draw_horizon(snapshot,own,cap=55)/55,
        max((q.get('tenpai_prob',0.) for q in profiles.values()),default=0.),
        max((sum(len(m.get('tiles',[]))==4 for m in (snapshot.get('opponent_melds') or {}).get(str(p),[])) for p in active),default=0)/4,
        float(limit is not None),float(limit is not None and limit['zimo_mode']=='add_fan'),
        float(mode=='none'),float(mode=='until_draw'),float(mode=='higher_until_draw'),
        float(mode not in ('none','until_draw','higher_until_draw')),min(32,passed)/32,
        min(32,offer)/32,float(kind in ('hu','guo')),float(V.is_rob_kong(state))]
    common=ready+context
    result=[1.]+risk+common+[sign*v for v in common]
    if len(result)!=len(FEATURE_NAMES) or any(not math.isfinite(v) or abs(v)>1+1e-12 for v in result):
        raise ValueError('bounded public terminal features required')
    return [max(-1.,min(1.,float(v))) for v in result]

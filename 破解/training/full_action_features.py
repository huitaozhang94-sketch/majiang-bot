"""Public conditional shape/risk inputs; no calibrated chance or net EV.

Different per-measure extrema can arise from different peng-followup discards.
They are model inputs, never a claimed jointly attainable optimal continuation.
"""
from collections import Counter
import math
from . import action_successors as A,payout_risk as P
from .terminal_features import future_local_capacity

FEATURE_VERSION='public-full-action-v2-replacement-consumption'
ACTION_NAMES=['discard','peng','guo','an','ming','bu']
SHAPE_NAMES=['shanten_div6','improving_copies_div108','live_copies_div108','wait_types_div27',
    'wait_fraction','mean_pattern_div32','minimum_pattern_div32','maximum_pattern_div32',
    'mean_selfdraw_div32','uniform_four_draw_hit','uniform_four_draw_income_div96',
    'sequence_companion_support','wait_peer_lack_fraction','wait_future_local_capacity',
    'pairs_div7','seven_pairs_eligible','seven_pairs_shanten_div6','closed','melds_div4','quads_div4',
    'concealed_quad_types_div3','triplet_types_div4','flush_shape_fraction','flush_declared_compatible',
    'middle_material_fraction','jiang_material_fraction','straight_coverage_div9',
    'straight_meld_capacity','lack_copies_div13','legal_current_suits','gold_hook_distance_div4']
CONTEXT_NAMES=['active_opponents_div3','remaining_div55','own_draw_horizon_div55','maximum_peer_threat',
    'maximum_peer_quads_div4','cap32_known','selfdraw_add_fan_known',
    'pass_rule_none','pass_rule_until_draw','pass_rule_higher','pass_rule_unknown',
    'before_melds_div4','before_pair_units_div7','before_closed']
SPECIAL_NAMES=['replacement_pending','conditional_on_no_rob','required_followup_discard',
    'conditional_kong_units_div6','proposed_tile_exposure_defined']
FOLLOWUP_NAMES=['followup_discard_min_raw_risk','followup_discard_mean_raw_risk','followup_discard_max_raw_risk']
BASE_NAMES=(['bias']+['action_'+n for n in ACTION_NAMES]+SPECIAL_NAMES+
    ['proposed_tile_'+n for n in P.FEATURE_NAMES]+FOLLOWUP_NAMES+
    [f'shape_{stat}_{n}' for stat in ('min','mean','max') for n in SHAPE_NAMES]+
    [f'mean_concealed_count_{n}_div4' for n in range(27)]+['context_'+n for n in CONTEXT_NAMES])
INTERACTION_CONTEXTS=['context_active_opponents_div3','context_remaining_div55',
    'context_own_draw_horizon_div55','context_maximum_peer_threat']
INTERACTION_CANDIDATES=['shape_min_shanten_div6','shape_mean_improving_copies_div108',
    'shape_mean_live_copies_div108','shape_mean_mean_pattern_div32','shape_mean_uniform_four_draw_income_div96',
    'shape_mean_closed','shape_mean_seven_pairs_eligible','shape_mean_flush_shape_fraction',
    'followup_discard_max_raw_risk','conditional_kong_units_div6']+['action_'+n for n in ACTION_NAMES]
PAIRS=[(c,a) for c in INTERACTION_CONTEXTS for a in INTERACTION_CANDIDATES]
FEATURE_NAMES=BASE_NAMES+[a+'*'+b for a,b in PAIRS]


def _closed(state):
    own=state['my_index']
    return all(len(m['tiles'])==4 and m.get('from_who')==own and type(m.get('from_who')) is int
               for m in state.get('melds') or [])


def draw_window(state,replacement,cap=4):
    """Fixed active-player cycle only; no future claims or opponent exits."""
    A.helpers()
    import strategy_value as S
    import defense as D
    if not replacement:return S.own_draw_horizon(state,state['my_index'],cap=cap)
    remain=state.get('remaining_tiles');active=D.alive_opponents(state,state['my_index'])
    if type(remain) is not int or remain<1 or not active:
        raise ValueError('kong needs a known remaining replacement tile')
    return min(cap,1+(remain-1)//(len(active)+1))


def _shape(state,replacement):
    A.helpers()
    import decision_value as V
    import strategy_value as S
    import public_feasibility as PF
    import defense as D
    import infer as I
    from tile_state import tile_code
    hand=[tile_code(t) for t in state['hand']];melds=state.get('melds') or [];mk=len(melds);own=state['my_index']
    visible=PF.inventory_evidence(state,own)['counts'];value=V.summary(hand,mk,state,visible)
    waits=value['waits'];outs=sum(w['count'] for w in waits.values())
    pool=sum(max(0,4-visible.get(c,0)) for c in range(27));active=D.alive_opponents(state,own)
    profiles=I.infer_all(state,own);horizon=draw_window(state,replacement)
    mean=lambda f:sum(w['count']*f(c,w) for c,w in waits.items())/outs if outs else 0.
    patterns=[min(32,w['fan'])/32 for w in waits.values()];miss=1.
    for n in range(min(horizon,pool)):miss*=max(0,pool-outs-n)/(pool-n)
    def sequence_support(c):
        rank=c%9;total=0
        for start in range(max(0,rank-2),min(6,rank)+1):
            x,y=[c//9*9+r for r in range(start,start+3) if r!=rank]
            total+=max(0,4-visible.get(x,0))*max(0,4-visible.get(y,0))
        return total/48
    def peer_average(c,f):return sum(f(p,profiles.get(p,{})) for p in active)/max(1,len(active))
    cnt=Counter(hand);full=list(hand);meld_suits=set()
    for meld in melds:
        group=[tile_code(t) for t in meld['tiles']];full+=group[:3];meld_suits.add(group[0]//9)
    eligible=not melds and len(hand)==13;pairs=sum(n//2 for n in cnt.values())
    values=[max(0,value['shanten'])/6,value['ukeire']/108,outs/108,len(waits)/27,outs/max(1,pool),
        mean(lambda c,w:min(32,w['fan'])/32),min(patterns,default=0.),max(patterns,default=0.),
        mean(lambda c,w:min(32,2*w['fan'])/32),1-miss,
        S.ready_value(value,pool,horizon,exit_credit=0.)*2*len(active)/96,
        mean(lambda c,w:sequence_support(c)),
        mean(lambda c,w:peer_average(c,lambda p,q:float(q.get('dingque')==c//9))),
        mean(lambda c,w:peer_average(c,lambda p,q:future_local_capacity(c,visible,q.get('n_melds',0),q.get('dingque')==c//9))),
        pairs/7,float(eligible),max(0,6-pairs)/6 if eligible else 1.,float(_closed(state)),mk/4,
        sum(len(m['tiles'])==4 for m in melds)/4,sum(n==4 for n in cnt.values())/3,
        sum(n>=3 for n in cnt.values())/4,max((sum(c//9==s for c in full) for s in range(3)),default=0)/13,
        float(len(meld_suits)<=1),sum(c%9 not in (0,8) for c in full)/13,
        sum(c%9 in (1,4,7) for c in full)/13,max((len({c%9 for c in hand if c//9==s}) for s in range(3)),default=0)/9,
        float(mk<=1),sum(c//9==state['dingque_suit'] for c in full)/13,float(V.legal_suits(hand,state)),(4-mk)/4]
    return dict(zip(SHAPE_NAMES,values)),cnt


def features(observation,action):
    original,evidence=A.public_state(observation);projection=A.project(observation,action)
    A.helpers()
    import room_rules as RR
    import decision_value as V
    import strategy_value as S
    import defense as D
    import infer as I
    from tile_state import tile_code
    room=observation.get('room')
    bound=lambda s:RR.bind({'state':s,'room':room})['state']
    state=bound(original);own=state['my_index'];active=D.alive_opponents(state,own);profiles=I.infer_all(state,own)
    remain=state.get('remaining_tiles')
    if type(remain) is not int or remain<0 or not active:raise ValueError('known active wall context required')
    kind=action['type'];name=action['kind'] if kind=='gang' else kind
    result={'bias':1.};result.update({'action_'+n:float(n==name) for n in ACTION_NAMES})
    conditional_units=(2*len(active) if name=='an' else len(active)+1 if name=='ming' else len(active) if name=='bu' else 0.)
    exposure=kind=='discard' or name=='bu'
    result.update(replacement_pending=float(projection['replacement_draw_not_sampled']),
        conditional_on_no_rob=float(projection['conditional_on_no_rob_kong']),required_followup_discard=float(kind=='peng'),
        conditional_kong_units_div6=conditional_units/6,proposed_tile_exposure_defined=float(exposure))
    risk=P.public_features(state,action['tile'])['x'] if exposure else [0.]*len(P.FEATURE_NAMES)
    result.update(zip(['proposed_tile_'+n for n in P.FEATURE_NAMES],risk))
    followups=[];shapes=[];counts=[]
    if kind=='peng':
        claim=bound(projection['state_after_claim'])
        followups=[P.public_features(claim,b['followup_discard'])['x'][P.FEATURE_NAMES.index('raw_risk')]
                   for b in projection['branches']]
    for b in projection['branches']:
        shape,cnt=_shape(bound(b['state']),projection['replacement_draw_not_sampled']);shapes.append(shape);counts.append(cnt)
    result.update(zip(FOLLOWUP_NAMES,[min(followups,default=0.),sum(followups)/len(followups) if followups else 0.,max(followups,default=0.)]))
    for n in SHAPE_NAMES:
        values=[s[n] for s in shapes]
        for stat,v in (('min',min(values)),('mean',sum(values)/len(values)),('max',max(values))):result[f'shape_{stat}_{n}']=v
    for c in range(27):result[f'mean_concealed_count_{c}_div4']=sum(cnt[c] for cnt in counts)/(4*len(counts))
    limit=V.room_limit(state);mode=state.get('passed_win_rule');root_counts=Counter(tile_code(t) for t in state['hand'])
    context=[len(active)/3,min(55,remain)/55,S.own_draw_horizon(state,own,cap=55)/55,
        max((profiles.get(p,{}).get('tenpai_prob',0.) for p in active),default=0.),
        max((sum(len(m.get('tiles',[]))==4 for m in (state.get('opponent_melds') or {}).get(str(p),[])) for p in active),default=0)/4,
        float(limit is not None and limit['multiplier_cap']==32),float(limit is not None and limit['zimo_mode']=='add_fan'),
        float(mode=='none'),float(mode=='until_draw'),float(mode=='higher_until_draw'),
        float(mode not in ('none','until_draw','higher_until_draw')),len(state.get('melds') or [])/4,
        sum(n//2 for n in root_counts.values())/7,float(_closed(state))]
    result.update(zip(['context_'+n for n in CONTEXT_NAMES],context))
    for a,b in PAIRS:result[a+'*'+b]=result[a]*result[b]
    vector=[float(result[n]) for n in FEATURE_NAMES]
    if any(not math.isfinite(v) or v< -1e-12 or v>1+1e-12 for v in vector):
        raise ValueError('bounded public full-action features required')
    return [max(0.,min(1.,v)) for v in vector]

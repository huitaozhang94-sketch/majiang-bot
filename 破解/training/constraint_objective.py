"""Dual pressures for the unchanged whole-round hu>=.90/dealin<=.25 goal.

This module supplies an objective, not evidence that a model meets the goal.
Only complete games update duals. Separate event critics keep changing dual
weights out of value targets. No game state or concealed information is read.
"""
import math

HU_TARGET=.90
DEALIN_TARGET=.25
MAX_WEIGHT=100.


def new_state():
    return {'target_hu_rate':HU_TARGET,'target_dealin_rate':DEALIN_TARGET,
        'hu_weight':1.,'dealin_weight':1.,'updates':0}


def _number(value,low,high):
    if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError('invalid constraint number')
    return float(value)


def validate(state):
    if not isinstance(state,dict) or state.get('target_hu_rate')!=HU_TARGET or state.get('target_dealin_rate')!=DEALIN_TARGET:
        raise ValueError('constraint targets must remain hu .90 and dealin .25')
    for key in ('hu_weight','dealin_weight'):_number(state.get(key),0,MAX_WEIGHT)
    if type(state.get('updates')) is not int or state['updates']<0:raise ValueError('invalid dual update count')
    return state


def score(state,hu_rate,dealin_rate):
    validate(state);hu=_number(hu_rate,0,1);dealin=_number(dealin_rate,0,1)
    return state['hu_weight']*(hu-HU_TARGET)+state['dealin_weight']*(DEALIN_TARGET-dealin)


def advantage(state,hu,dealin,hu_value,dealin_value):
    validate(state)
    if hu not in (0,1) or dealin not in (0,1):raise ValueError('expected whole-round event indicators')
    hv=_number(hu_value,0,1);dv=_number(dealin_value,0,1)
    return state['hu_weight']*(hu-hv)-state['dealin_weight']*(dealin-dv)


def update(state,games,learning_rate=.1):
    """Pure batch update; rates weight complete games equally, never decisions.

    Dual descent increases pressure on violated constraints and releases pressure
    when a constraint has slack. Bounded weights give no convergence guarantee;
    sampled batch feasibility is not completion proof.
"""
    validate(state);rate=_number(learning_rate,1e-9,10)
    if not isinstance(games,list) or not games:raise ValueError('empty complete-game batch')
    wins=deals=0;seeds=set()
    for game in games:
        if not isinstance(game,dict) or game.get('terminal') is not True:raise ValueError('incomplete game batch')
        seed=game.get('seed');seat=game.get('candidate_seat')
        if type(seed) is not int or seed in seeds or type(seat) is not int or not 0<=seat<4:
            raise ValueError('invalid or repeated game identity')
        seeds.add(seed)
        for key in ('hu','dealin'):
            values=game.get(key)
            if not isinstance(values,list) or len(values)!=4 or any(type(v) is not int or v<0 for v in values):
                raise ValueError('invalid whole-round outcome counts')
        wins+=game['hu'][seat]>0;deals+=game['dealin'][seat]>0
    hu=wins/len(games);dealin=deals/len(games)
    result={**state,'hu_weight':max(0.,min(MAX_WEIGHT,state['hu_weight']+rate*(HU_TARGET-hu))),
        'dealin_weight':max(0.,min(MAX_WEIGHT,state['dealin_weight']+rate*(dealin-DEALIN_TARGET))),
        'updates':state['updates']+1}
    metrics={'scope':'training_batch_only_not_goal_verification','games':len(games),
        'target_hu_rate':HU_TARGET,'target_dealin_rate':DEALIN_TARGET,
        'hu_rate':hu,'dealin_rate':dealin,'hu_shortfall':max(0.,HU_TARGET-hu),
        'dealin_excess':max(0.,dealin-DEALIN_TARGET),
        'point_targets_met':hu>=HU_TARGET and dealin<=DEALIN_TARGET}
    return result,metrics

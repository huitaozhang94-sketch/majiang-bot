"""Real executed-discard outcomes. No oracle can-ron labels or hidden inputs."""
import copy
import math
import sys
from pathlib import Path
from . import risk_calibration as Risk

LABEL='observed_ron_given_executed_discard'
PUBLIC_KEYS=('hand','melds','opponent_melds','discards','river','my_index','is_my_turn',
             'turn_counts','remaining_tiles','dingque_suit','dingque_suits','won_players','present_seats')
FEATURE_NAMES=list(Risk.FEATURES)+['unseen_minus2','unseen_minus1','unseen_plus1','unseen_plus2',
    'sequence_companion_support_div48','feasible_active_fraction','candidate_suit_main_conf','max_public_quads_div4']

def model_input(row):
    x=row.get('x')
    if not isinstance(x,list) or len(x)!=20 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in x):
        raise ValueError('finite public20 feature vector required')
    return list(map(float,x))

def public_features(state,code):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
    import defense as D
    import infer as I
    import public_feasibility as PF
    from tile_state import tile_code
    state={k:copy.deepcopy(state[k]) for k in PUBLIC_KEYS if k in state}
    if code not in [tile_code(t) for t in state.get('hand',[])]:raise ValueError('executed tile absent from pre-action hand')
    own=state.get('my_index');evidence=PF.inventory_evidence(state,own)
    if not evidence['verified']:raise ValueError('unverified physical inventory')
    vis=evidence['counts'];unseen=lambda c:max(0,4-vis.get(c,0));rank=code%9
    base=Risk.features(state,code)
    neighbors=[unseen(code+d)/4 if 0<=rank+d<=8 else 0. for d in (-2,-1,1,2)]
    support=0
    for start in range(max(0,rank-2),min(6,rank)+1):
        a,b=[code//9*9+r for r in range(start,start+3) if r!=rank]
        support+=unseen(a)*unseen(b)
    active=D.alive_opponents(state,own);profiles=I.infer_all(state,own)
    feasible=[PF.ron_structure(state,p,code,own,evidence)['can_ron'] is not False for p in active]
    confidence=max((profiles[p]['main_conf'] for p in active if p in profiles and profiles[p]['main_suit']==code//9),default=0.)
    quads=max((sum(len(m.get('tiles',[]))==4 for m in (state.get('opponent_melds') or {}).get(str(p),[])) for p in active),default=0)
    x=base+neighbors+[support/48,sum(feasible)/max(1,len(active)),confidence,quads/4]
    return {'x':model_input({'x':x}),'hard_zero':not any(feasible),'inventory_verified':True}

def label_windows(events):
    rows=[];rejected=[];pending=None;previous=-1
    def close(complete):
        nonlocal pending
        if pending is None:return
        if not complete or pending.get('invalid'):
            rejected.append({'hand_id':pending['root']['hand_id'],'seq':pending['root']['seq'],
                             'reason':pending.get('invalid','response_window_incomplete')})
        else:
            root=pending['root'];pub=copy.deepcopy(root['public'])
            row={**pub,'hand_id':root['hand_id'],'seq':root['seq'],'actor':root['actor'],'tile':root['tile'],
                 'y':int(pending['loss']>0),'gross_ron_loss':pending['loss'],
                 'response_complete':True,'label_semantics':LABEL,'packet_ids':sorted(pending['packets'])}
            model_input(row)
            if row.get('hard_zero') and row['y']:raise ValueError('observed ron contradicts public hard-zero')
            rows.append(row)
        pending=None
    for e in events:
        if type(e.get('seq')) is not int or e['seq']<=previous:raise ValueError('ordered unique native sequence required')
        previous=e['seq'];kind=e['kind']
        if kind in ('draw','claim','end'):close(True)
        elif kind in ('hand_start','gap'):close(False)
        elif kind=='discard':
            close(True)
            if e.get('own') and e.get('public'):
                if type(e.get('actor')) is not int or e['actor'] not in range(4) or type(e.get('tile')) is not int or e['tile'] not in range(27):raise ValueError('invalid executed discard')
                pending={'root':copy.deepcopy(e),'loss':0,'packets':set()}
        elif kind=='hu' and pending is not None:
            r=pending['root'];v=e.get('deltas')
            if (e.get('provider')!=r['actor'] or e.get('tile')!=r['tile'] or not isinstance(v,list)
                    or len(v)!=4 or sum(v)!=0 or v[r['actor']]>=0 or not e.get('packet_id')):
                pending['invalid']='mismatched_response_packet';continue
            if e['packet_id'] not in pending['packets']:
                pending['packets'].add(e['packet_id']);pending['loss']-=v[r['actor']]
    close(False)
    return rows,rejected

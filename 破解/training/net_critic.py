"""Experimental public-action terminal-net critic. No production registration.

Labels are model continuations, not historical alternative-action outcomes.
The user proverb catalog supplies test categories, never positive labels.
"""
from collections import Counter
import math
import numpy as np
from . import real_case_curriculum as C
from .fast_shanten import xiangting

KINDS=('discard','peng','gang_an','gang_bu','gang_ming','guo','hu','zimo')
FEATURES=['bias','root_shanten_div8','active_opponents_div3','wall_div55',
    'pairs_div7','triplets_div4','largest_suit_div14','meld_count_div4','lack_tiles_div14',
    'concealed_route_possible']+['action_'+k for k in KINDS]+[
    'tile_rank_div9','own_tile_copies_div4','public_candidate_copies_div4',
    'after_shanten_div8','after_pairs_div7','after_concealed_route_possible']


def features(value,action):
    # White-list the public observation; never access any sampled env object.
    state=value.get('observation',value.get('state',{}))
    s={k:state[k] for k in C.PUBLIC_FIELDS if k in state}
    h=[C._tile(t) for t in s['hand']];melds=s.get('melds',[]);k=len(melds)
    if len(h)+3*k not in (13,14):raise ValueError('valid physical action root required')
    p=s.get('my_index');lack=s.get('dingque_suit');winners=s.get('won_players') or []
    if type(p) is not int or p not in range(4) or p in winners:raise ValueError('active actor required')
    kind=action.get('type');code=action.get('tile');after=list(h);ak=k
    concealed=all(m.get('gang_kind',m.get('kind'))=='an' for m in melds)
    after_concealed=concealed
    if kind=='gang':kind='gang_'+str(action.get('kind'))
    if kind not in KINDS:raise ValueError('unsupported action')
    remove={'discard':1,'peng':2,'gang_an':4,'gang_bu':1,'gang_ming':3}.get(kind,0)
    if remove:
        if type(code) is not int or code not in range(27) or after.count(code)<remove:raise ValueError('candidate tiles absent')
        if kind=='gang_bu' and not any(m.get('type')=='peng' and all(C._tile(t)==code for t in m['tiles']) for m in melds):raise ValueError('missing added-kong pung')
        for _ in range(remove):after.remove(code)
    if kind in ('peng','gang_an','gang_ming'):ak+=1
    if kind in ('peng','gang_bu','gang_ming'):after_concealed=False
    if kind=='hu':
        if s.get('pending_tile') is None:raise ValueError('missing incoming win tile')
        after.append(C._tile(s['pending_tile']))
    public=list(h)+[C._tile(t) for t in s.get('river',[])]
    public += [C._tile(t) for m in melds for t in m.get('tiles',[])]
    public += [C._tile(t) for q,ms in (s.get('opponent_melds') or {}).items() if str(q)!=str(p) for m in ms for t in m.get('tiles',[])]
    cnt=Counter(h);acnt=Counter(after);wall=s.get('remaining_tiles')
    if type(wall) is not int or not 0<=wall<=55 or any(n>4 for n in Counter(public).values()):raise ValueError('inconsistent public inventory')
    x=[1.,(xiangting(h,k)+1)/8,(3-len(winners))/3,wall/55,
       sum(n//2 for n in cnt.values())/7,sum(n>=3 for n in cnt.values())/4,
       max((sum(t//9==suit for t in h) for suit in range(3)),default=0)/14,k/4,
       sum(t//9==lack for t in h)/14,float(concealed)]
    x += [float(kind==name) for name in KINDS]
    x += [((code%9+1)/9 if type(code) is int else 0.),cnt.get(code,0)/4,
          public.count(code)/4 if type(code) is int else 0.,(xiangting(after,ak)+1)/8,
          sum(n//2 for n in acnt.values())/7,float(after_concealed)]
    if len(x)!=len(FEATURES) or any(not math.isfinite(v) or not 0<=v<=1 for v in x):raise ValueError('bounded public action features required')
    return x


def fit(rows,*,l2=10.):
    if len(rows)<2 or any(r.get('terminal_complete') is not True or r.get('ledger_conserved') is not True for r in rows):raise ValueError('complete reconciled continuation labels required')
    x=np.asarray([r['x'] for r in rows],dtype=float);y=np.asarray([r['target_net'] for r in rows],dtype=float)
    if x.shape!=(len(rows),len(FEATURES)) or not np.isfinite(x).all() or not np.isfinite(y).all() or not np.equal(x[:,0],1).all():raise ValueError('finite aligned feature/target matrix required')
    if not math.isfinite(l2) or l2<=0:raise ValueError('positive fixed regularization required')
    counts=Counter(r['hand_id'] for r in rows);n=len(rows);weights=np.array([n/(len(counts)*counts[r['hand_id']]) for r in rows])
    reg=np.diag([0.]+[l2]*(len(FEATURES)-1))
    w=np.linalg.solve(x.T@(weights[:,None]*x)+reg,x.T@(weights*y))
    return {'schema':'experimental-public-terminal-ridge-v1','weights':w.tolist(),'features':FEATURES,
            'l2':l2,'rows':n,'hands':len(counts),'group_balanced':True,'production_enabled':False,
            'label_scope':'sampled conditional-model terminal net; not observed counterfactual outcomes'}


def predict(model,x):
    x=np.asarray(x,dtype=float);w=np.asarray(model['weights'],dtype=float)
    if x.ndim!=2 or x.shape[1]!=len(FEATURES) or w.shape!=(len(FEATURES),) or not np.isfinite(x).all() or not np.isfinite(w).all():raise ValueError('aligned finite prediction matrix required')
    return (x@w).tolist()

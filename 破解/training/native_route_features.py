"""Small public-only features for one complete Native route choice per hand."""
from collections import Counter
import numpy as np
from engine import mj_engine as M
from srv.tile_state import visible_counts
from .native_route_policy import candidate_routes,code,N

SHARED=('bias','wall','lack','melds','pairs','triples','quads','singles','shanten',
    'terminals','largest_suit','second_suit','public_tiles','opponent_melds','won_players')
SPECIFIC=('material','material_squared','pairs_in_target','triples_in_target','distinct',
    'adjacent','gapped','opponents_lack_target','unseen_relevant','terminals_target','off_target_pairs')
FEATURES=tuple(kind+':'+name for kind in ('flush','seven_pairs') for name in SHARED+SPECIFIC)
SCHEMA='complete-native-route-public-features-v1'


def encode(obs,route):
    routes=candidate_routes(obs)
    if route not in routes:raise ValueError('publicly eligible route required')
    if route['mode']=='auto':return [0.]*len(FEATURES)
    s=N._canonical_state(obs);hand=[code(t) for t in s['hand']];c=Counter(hand)
    melds=s.get('melds') or [];counts=[sum(n for t,n in c.items() if t//9==suit) for suit in range(3)]
    visible=visible_counts(s);pairs=sum(n//2 for n in c.values());lack=s['dingque_suit'];hero=s['my_index']
    opponents=[m for seat,groups in (s.get('opponent_melds') or {}).items() if str(seat)!=str(hero) for m in groups]
    shared=[1.,s.get('remaining_tiles',0)/55,counts[lack]/14,len(melds)/4,pairs/7,
        sum(n>=3 for n in c.values())/4,sum(n==4 for n in c.values())/3,
        sum(n==1 for n in c.values())/14,(M.xiangting(hand,len(melds))+1)/9,
        sum(n for t,n in c.items() if t%9 in (0,8))/14,
        max(counts)/14,sorted(counts)[-2]/14,sum(visible.values())/108,len(opponents)/12,
        len(s.get('won_players') or []) /3]
    if route['mode']=='flush':
        suit=route['suit'];sub={t:n for t,n in c.items() if t//9==suit};material=(counts[suit]+3*len(melds))/14
        dqs=s.get('dingque_suits') or {};dqs=dqs.items() if isinstance(dqs,dict) else enumerate(dqs)
        specific=[material,material**2,sum(n//2 for n in sub.values())/7,sum(n>=3 for n in sub.values())/4,
            len(sub)/9,sum(min(sub.get(suit*9+i,0),sub.get(suit*9+i+1,0)) for i in range(8))/14,
            sum(min(sub.get(suit*9+i,0),sub.get(suit*9+i+2,0)) for i in range(7))/14,
            sum(str(seat)!=str(hero) and value==suit for seat,value in dqs)/3,
            sum(4-visible.get(t,0) for t in range(suit*9,suit*9+9))/36,
            sum(n for t,n in sub.items() if t%9 in (0,8))/14,
            sum(n//2 for t,n in c.items() if t//9!=suit and t//9!=lack)/7]
    else:
        clean={t:n for t,n in c.items() if t//9!=lack};pair_units=sum(n//2 for n in clean.values());material=pair_units/7
        specific=[material,material**2,material,sum(n>=3 for n in clean.values())/4,len(clean)/14,
            sum(n==1 for n in clean.values())/14,sum(n==3 for n in clean.values())/4,0.,
            sum(4-visible.get(t,0) for t,n in clean.items() if n%2)/56,
            sum(n for t,n in clean.items() if t%9 in (0,8))/14,counts[lack]/14]
    x=shared+specific;zeros=[0.]*len(x);x=x+zeros if route['mode']=='flush' else zeros+x
    if len(x)!=len(FEATURES) or not np.isfinite(x).all():raise ValueError('finite complete route features required')
    return x


def choose(obs,model):
    if model.get('feature_schema')!=SCHEMA or model.get('features')!=list(FEATURES):raise ValueError('route feature schema mismatch')
    routes=candidate_routes(obs);x=np.asarray([encode(obs,r) for r in routes]);w=np.asarray(model['weights'])
    if w.shape!=(len(FEATURES),) or not np.isfinite(w).all():raise ValueError('finite route weights required')
    predicted=x@w;best=int(np.argmax(predicted));margin=model['minimum_predicted_gain']
    if type(margin) not in (int,float) or not np.isfinite(margin) or margin<0:raise ValueError('cash margin required')
    return routes[best] if predicted[best]>margin else routes[0]

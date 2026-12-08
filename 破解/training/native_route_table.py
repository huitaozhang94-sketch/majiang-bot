"""Low-dimensional whole-route cash estimates; all eligible routes are scored.

Bins are model inputs, not eligibility vetoes. Negative learned value retains
Native. No Hu reward, fire penalty, ready-hand veto or hand-tuned cash offset.
"""
from collections import Counter
import copy
import math
from .native_route_policy import NativeRoutePolicy,candidate_routes,code,N

KIND='complete-native-route-cash-table-v1'


def group(obs,route,granularity):
    if granularity not in ('coarse','fine') or route not in candidate_routes(obs):raise ValueError('known public eligible route and bins required')
    if route['mode']=='auto':return 'auto'
    s=N._canonical_state(obs);c=Counter(code(t) for t in s['hand'])
    if route['mode']=='flush':
        material=sum(n for t,n in c.items() if t//9==route['suit'])+3*len(s.get('melds') or [])
        bucket=('le6' if material<=6 else '7to8' if material<=8 else 'ge9') if granularity=='coarse' else ('le6' if material<=6 else str(material) if material<=9 else 'ge10')
        return 'flush:'+bucket
    pairs=sum(n//2 for t,n in c.items() if t//9!=s['dingque_suit'])
    bucket=('le2' if pairs<=2 else '3to4' if pairs<=4 else 'ge5') if granularity=='coarse' else ('le2' if pairs<=2 else str(pairs) if pairs<=4 else 'ge5')
    return 'seven_pairs:'+bucket


def choose(obs,model):
    if model.get('kind')!=KIND or model.get('granularity') not in ('coarse','fine'):raise ValueError('whole-route cash table required')
    values=model['values']
    if not isinstance(values,dict) or any(type(v) not in (int,float) or not math.isfinite(v) for v in values.values()):raise ValueError('finite cash table required')
    routes=candidate_routes(obs);pred=[0. if r['mode']=='auto' else values.get(group(obs,r,model['granularity']),0.) for r in routes]
    best=max(range(len(routes)),key=lambda i:pred[i]);return routes[best] if pred[best]>0 else routes[0]


class OfflineNativeRouteTablePolicy(NativeRoutePolicy):
    def __init__(self,name,model,*,expected_source):
        if model.get('kind')!=KIND or model.get('producer_source')!=expected_source:raise ValueError('source-bound route table required')
        super().__init__(name);self.model=copy.deepcopy(model);self.enabled=False;self.selected=False;self.selection=None

    def begin_episode(self,hero,seed,*,enabled=False):
        self.configure(hero,{'mode':'auto','suit':None},f'offline-route-table:{seed}')
        self.enabled=enabled;self.selected=False;self.selection=None

    def __call__(self,obs,legal):
        if self.enabled and not self.selected and obs['state'].get('my_index')==self.hero:
            s=N._canonical_state(obs);dqs=s.get('dingque_suits') or {}
            values=list(dqs.values()) if isinstance(dqs,dict) else list(dqs)
            if len(values)==4 and all(type(v) is int and v in range(3) for v in values):
                route=choose(obs,self.model);self.configure(self.hero,route,self.scope_id)
                self.selected=True;self.selection={'route':copy.deepcopy(route),'public_state':copy.deepcopy(obs)}
        return super().__call__(obs,legal)

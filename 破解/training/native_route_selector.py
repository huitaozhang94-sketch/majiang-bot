"""Offline full-game evaluator policy; never connected to production actions."""
import copy
from .native_route_policy import NativeRoutePolicy,N
from .native_route_features import choose


class OfflineNativeRoutePolicy(NativeRoutePolicy):
    def __init__(self,name,model,*,expected_source):
        if model.get('kind')!='complete-native-route-cash-v1' or model.get('producer_source')!=expected_source:
            raise ValueError('source-bound whole-route model required')
        super().__init__(name);self.model=copy.deepcopy(model);self.enabled=False;self.selected=False;self.selection=None

    def begin_episode(self,hero,seed,*,enabled=False):
        self.configure(hero,{'mode':'auto','suit':None},f'offline-route-validation:{seed}')
        self.enabled=enabled;self.selected=False;self.selection=None

    def __call__(self,obs,legal):
        if self.enabled and not self.selected and obs['state'].get('my_index')==self.hero:
            s=N._canonical_state(obs);dqs=s.get('dingque_suits') or {}
            values=list(dqs.values()) if isinstance(dqs,dict) else list(dqs)
            if len(values)==4 and all(type(v) is int and v in range(3) for v in values):
                route=choose(obs,self.model);self.configure(self.hero,route,self.scope_id)
                self.selected=True;self.selection={'route':copy.deepcopy(route),'public_state':copy.deepcopy(obs)}
        return super().__call__(obs,legal)

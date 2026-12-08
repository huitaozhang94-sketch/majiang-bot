"""Offline full-game policy for one learned, explicitly simulated Hu/pass choice."""
from collections import Counter
import copy
from .recorded_native_profile import RecordedNativePolicy,CONTROLS
from . import confirmed_ron_budget as B


class OfflineConfirmedRonPolicy(RecordedNativePolicy):
    def __init__(self,name,model,*,expected_source,simulate_manual_choices=False):
        if (model.get('kind')!=B.KIND or model.get('producer_source')!=expected_source
            or model.get('passed_win_rule')!=B.PASSED_RULE or model.get('response_semantics')!=B.RESPONSE_SEMANTICS):
            raise ValueError('source-bound confirmed combined-pass model required')
        super().__init__(name);self.model=copy.deepcopy(model);self.expected_source=expected_source
        self.simulate_manual_choices=simulate_manual_choices is True;self.enabled=False;self.hero=None
        self.decided=False;self.selection=None;self.stats=Counter()

    def begin_episode(self,hero,seed,*,enabled=False):
        self.enabled=False;self.hero=None;self.decided=False;self.selection=None
        if type(hero) is not int or hero not in range(4) or type(seed) is not int or type(enabled) is not bool:
            raise ValueError('confirmed complete offline episode required')
        if enabled and not self.simulate_manual_choices:raise ValueError('explicit offline manual-choice simulation required')
        self.hero=hero;self.enabled=enabled

    def __call__(self,obs,legal):
        native=super().__call__(obs,legal)
        if (not self.enabled or self.decided or obs['state'].get('my_index')!=self.hero
            or native!={'type':'hu'} or not {'hu','guo'}<={a.get('type') for a in legal}):return native
        self.decided=True
        advice=B.recommend(obs,legal,native,self.model,expected_source=self.expected_source,
            controls=CONTROLS,manual_plan={'mode':'auto','suit':None})
        self.stats[advice['status']]+=1
        if not advice['applicable']:return native
        if (advice['action'] is not None or advice['execution_authorized']
            or not advice['human_confirmation_required']):raise ValueError('advice must remain manual-only')
        if not self.simulate_manual_choices:raise ValueError('offline execution permission changed')
        action=advice['suggested_action']
        if action not in legal:raise ValueError('legal simulated response required')
        # Generic evaluator keeps the historical selected_route column; its
        # value here is explicitly a Hu/Guo action, never a claimed hand route.
        self.selection={'route':copy.deepcopy(action),'advice':advice}
        self.stats['learned_pass']+=action=={'type':'guo'}
        return action

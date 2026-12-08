"""One learned intervention followed by the Native continuation used in labels.

Caller must confirm a new hand/episode before resetting history. Unknown or
reconnected history starts with Native only. Same-state retries keep advice.
"""
import copy
import json
from .net_margin_policy import MarginNetResearchSelector
from .net_research_selector import NetResearchSelector
from .terminal_features import PUBLIC_FIELDS


class SingleInterventionSelector(MarginNetResearchSelector):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.used=True;self._pending=None;self._pending_signature=None

    def reset_history(self):
        self.used=False;self._pending=None;self._pending_signature=None

    def _signature(self,obs,legal,controls,manual_plan):
        state=obs.get('state') or {}
        try:
            public={k:state[k] for k in PUBLIC_FIELDS if k in state}
            return json.dumps({'room':obs.get('room'),'state':public,
                'lifecycle':{k:state.get(k) for k in ('game_over','stage','current_player','my_index','round_number')},
                'simulate_manual_choices':self.simulate_manual_choices,'expected_source':self.expected_source,'model':self.model,
                'available':sorted(set(obs.get('available') or [])),
                'legal':sorted(json.dumps(a,sort_keys=True) for a in legal),'controls':controls,'manual_plan':manual_plan},
                sort_keys=True,separators=(',',':'))
        except (TypeError,ValueError):return None

    def select(self,obs,legal,baseline,*,controls,manual_plan):
        if not self.enabled:
            self._pending=None;self._pending_signature=None
            return super().select(obs,legal,baseline,controls=controls,manual_plan=manual_plan)
        signature=self._signature(obs,legal,controls,manual_plan)
        if self.used:
            if self._pending is not None and signature is not None and signature==self._pending_signature:
                result=dict(copy.deepcopy(self._pending),status='single_intervention_pending_retry')
                if result['requires_manual_confirmation'] and not self.simulate_manual_choices:result['action']=None
                return result
            self._pending=None;self._pending_signature=None
            native=NetResearchSelector(self.model,expected_source=self.expected_source,enabled=False,simulate_manual_choices=self.simulate_manual_choices)
            return dict(native.select(obs,legal,baseline,controls=controls,manual_plan=manual_plan),status='single_intervention_native_continuation')
        result=super().select(obs,legal,baseline,controls=controls,manual_plan=manual_plan)
        if result['advice_action']!=baseline:
            self.used=True;self._pending_signature=signature;self._pending=copy.deepcopy(result)
        return result

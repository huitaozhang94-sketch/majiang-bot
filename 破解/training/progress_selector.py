"""Experimental progress prior layered over the frozen, failed risk policy.

The predictor is reused; profitability must be established on fresh games.
"""
from .event_selector import EventResearchSelector
from .native_progress_guard import veto


class ProgressResearchSelector(EventResearchSelector):
    def select(self,obs,legal,baseline,*,manual_plan=None):
        result=super().select(obs,legal,baseline,manual_plan=manual_plan)
        action=result['action']
        if action is None or action==baseline:return result
        prior=veto(obs,baseline,action)
        if prior['veto']:
            return dict(result,action=baseline,model_action=action,progress_guard=prior,
                status='progress_guard:'+prior['reason'])
        return dict(result,progress_guard=prior)

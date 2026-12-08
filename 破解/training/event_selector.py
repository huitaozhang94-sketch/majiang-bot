"""Offline nonlinear event-policy adapter; native deployment is not authorized."""
import hashlib
import json
from . import joint_event_boost as B,joint_action_features as J
from .joint_selector import public_pool,canonical

KIND='native-relative-nonlinear-risk-policy-v1'


class EventResearchSelector:
    def __init__(self,model,strength=0.,*,enabled=False,simulate_manual_choices=False):
        if type(strength) not in (int,float) or not 0<=strength<=1:raise ValueError('bounded experimental strength required')
        self.model=model;self.strength=strength;self.enabled=enabled;self.simulate_manual_choices=simulate_manual_choices

    def select(self,obs,legal,baseline,*,manual_plan=None):
        if not self.enabled or self.strength==0:return {'action':baseline,'status':'disabled'}
        if any(a.get('type') in ('hu','zimo') for a in legal):
            return {'action':baseline if self.simulate_manual_choices else None,'native_action':baseline,'legal_actions':legal,
                'status':'native_win_decision_retained','requires_manual_confirmation':True}
        if not isinstance(manual_plan,dict) or manual_plan.get('mode')!='auto':return {'action':baseline,'status':'manual_plan_or_unknown'}
        state=obs.get('state') or {};scope=self.model.get('context') or {}
        h=hashlib.sha256(json.dumps(state.get('room_options') or {},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if str(obs.get('room'))!=scope.get('room') or h!=scope.get('options_sha256') or state.get('passed_win_rule')!=scope.get('passed_win_rule'):
            return {'action':baseline,'status':'unsupported_rule_context'}
        try:
            if self.model.get('kind')!=KIND or self.model.get('training_eligible') is not True:raise ValueError('qualified nonlinear wrapper required')
            policy=self.model['policy'];allowed=self.model['allowed_kinds']
            if allowed!=list(B.F.SCOPES[policy['scope']]):raise ValueError('exact registered policy scope required')
            pool=public_pool(obs,legal);base=canonical(baseline)
            if not pool or base not in pool:return {'action':baseline,'status':'outside_training_scope'}
            types={a['type'] for a in pool};kind='meld_response' if {'peng','guo'}<=types else 'own_kong' if 'gang' in types else 'discard_ev'
            if kind not in allowed:return {'action':baseline,'status':'outside_policy_scope'}
            vectors=[J.features(obs,a) for a in pool];base_index=pool.index(base)
            heads=B.predict_pool(self.model['predictor'],vectors,baseline_index=base_index)
            kw=dict(baseline_index=base_index,kind=kind,allowed_kinds=allowed)
            if policy['mode']=='guard':chosen=B.F.select_index(heads,**kw,event_margin=policy['event_margin'],min_cash=0.)
            elif policy['mode']=='utility':chosen=B.S.select_index(heads,**kw,hu_value=policy['hu_value'],fire_value=policy['fire_value'])
            else:raise ValueError('registered policy mode required')
            token=hashlib.sha256(json.dumps({'x':vectors,'pool':pool,'base':base,'policy':policy},sort_keys=True,separators=(',',':')).encode()).digest()
            apply=int.from_bytes(token[:8],'big')/2**64<self.strength
            selected=chosen if apply else base_index
            action=baseline if selected==base_index else next(a for a in legal if canonical(a)==pool[selected])
            return {'action':action,'preferred_action':pool[chosen],'pool':pool,'signed_predictions':heads,
                'event_scores_are_calibrated_probabilities':False,'status':'offline_research_choice',
                'scope':'relative simulated scores; no live cash or calibrated probability claim'}
        except (ValueError,TypeError,KeyError,ArithmeticError):return {'action':baseline,'status':'whole_pool_fallback'}

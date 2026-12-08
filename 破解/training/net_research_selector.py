"""Disabled-by-default net-only adapter for complete-game research.

Positive win decisions stay manual in production. The explicit simulation flag
only permits offline evaluation to follow Hu/pass advice automatically.
"""
from collections import Counter
import hashlib
import json
from . import action_successors as A,joint_action_features as F,net_cash_policy as P,recorded_native_profile as N
from .joint_selector import canonical,public_pool as legacy_pool
from .full_action_model import valid_action,pool_digest

KIND='net-only-three-wall-research-v1'
POLICY={'mode':'cash_max','scopes':['discard_ev','own_kong','meld_response','ron_offer']}


def public_pool(obs,legal):
    pool=[canonical(a) for a in legal];types={a['type'] for a in pool}
    available={str(a).lower().replace('pass','guo') for a in obs.get('available') or []}
    if 'zimo' in available or 'tang' in available:return []
    if 'hu' in available and types!={'hu','guo'}:raise ValueError('complete offered Hu/pass menu required')
    result=legacy_pool(obs,legal)
    if result:return result
    # The earlier adapter deliberately omitted pure-ready discard pools. This
    # cohort collected them explicitly, including every breaking-ready option.
    if types!={'discard'}:return []
    state,_=A.public_state(obs);_,code=A.helpers()
    import decision_value as V
    hand=[code(t) for t in state['hand']];mk=len(state['melds']);remaining=state.get('remaining_tiles')
    if len(hand)+3*mk!=14 or state.get('is_my_turn') is not True or not V.legal_suits(hand,state):return []
    expected=[{'type':'discard','tile':t} for t in sorted(set(hand))]
    if 'gang' in available and state.get('has_drawn') is True and type(remaining) is int and remaining>0:
        expected += [{'type':'gang','tile':t,'kind':'an'} for t,n in sorted(Counter(hand).items()) if n==4]
        expected += [{'type':'gang','tile':code(m['tiles'][0]),'kind':'bu'} for m in state['melds'] if len(m['tiles'])==3 and code(m['tiles'][0]) in hand]
    if len(pool)<2 or any(not valid_action(a,'discard_ev') for a in pool) or pool_digest(pool)!=pool_digest(expected):
        raise ValueError('complete pure-ready legal pool required')
    return pool


class NetResearchSelector:
    def __init__(self,model,*,expected_source,enabled=False,simulate_manual_choices=False):
        self.model=model;self.expected_source=expected_source;self.enabled=enabled;self.simulate_manual_choices=simulate_manual_choices

    def select(self,obs,legal,baseline,*,controls,manual_plan):
        offered={str(a).lower() for a in obs.get('available') or []}|{str(a.get('type')).lower() for a in legal}
        win=bool(offered&{'hu','zimo','tang'})
        def result(action,status,**details):
            return dict(action=action if not win or self.simulate_manual_choices else None,advice_action=action,
                native_action=baseline,requires_manual_confirmation=win,status=status,**details)
        if not self.enabled:return result(baseline,'disabled')
        if offered&{'zimo','tang'}:return result(baseline,'native_selfdraw_retained')
        if not isinstance(manual_plan,dict) or manual_plan.get('mode')!='auto':return result(baseline,'manual_plan_or_unknown')
        state=obs.get('state') or {};model=self.model
        try:
            if (not isinstance(model,dict) or model.get('kind')!=KIND or model.get('policy')!=POLICY
                or model.get('producer_source')!=self.expected_source or model.get('profile')!=N.PROFILE
                or model.get('controls')!=N.CONTROLS or controls!=N.CONTROLS):raise ValueError('matching approved net model and baseline controls required')
            A.helpers();import room_rules as RR
            options_sha=hashlib.sha256(json.dumps(state.get('room_options') or {},sort_keys=True,separators=(',',':')).encode()).hexdigest()
            if str(obs.get('room'))!='178644' or options_sha!=RR.RULES_SHA256 or state.get('passed_win_rule')!='none':
                return result(baseline,'unsupported_rule_scenario')
            pool=public_pool(obs,legal);base=canonical(baseline)
            if not pool or base not in pool:return result(baseline,'outside_complete_training_pool')
            vectors=[F.features(obs,a) for a in pool];local=pool.index(base)
            heads=P.M.predict_pool(model['predictor'],vectors,baseline_index=local)
            chosen=P.choose(heads[0],baseline_index=local)
            action=baseline if chosen==local else next(a for a in legal if canonical(a)==pool[chosen])
            return result(action,'offline_net_cash_choice',signed_predictions=heads,
                event_scores_are_calibrated_probabilities=False)
        except (ValueError,TypeError,KeyError,ArithmeticError):return result(baseline,'whole_pool_fallback')

"""Offline joint-policy adapter; disabled by default and Hu stays manual.

No native integration or release authorization is supplied by this module.
Caller must reset history on reconnect/gap even if round identifiers repeat.
"""
from collections import Counter
import hashlib
import json
from . import action_successors as A,joint_action_features as F,joint_baseline_residual as R
from .full_action_model import valid_action,pool_digest


def canonical(a):
    result=dict(a)
    if result.get('type')=='pass':result['type']='guo'
    return result


def public_pool(obs,legal):
    pool=[canonical(a) for a in legal];types={a['type'] for a in pool}
    if 'zimo' in types:return []
    if types=={'hu','guo'}:
        if len(pool)!=2 or any(set(a)!={'type'} for a in pool):raise ValueError('complete ron pool required')
        return pool
    s,_=A.public_state(obs);_,code=A.helpers()
    import decision_value as V
    hand=[code(t) for t in s['hand']];mk=len(s['melds']);remaining=s.get('remaining_tiles')
    available={('guo' if a=='pass' else a) for a in obs.get('available') or []};expected=[]
    if {'peng','guo'}<=types:
        t=code(s.get('pending_tile'))
        if len(hand)+3*mk!=13 or t is None or hand.count(t)<2:return []
        expected=[{'type':'peng','tile':t},{'type':'guo'}]
        if 'gang' in available and hand.count(t)>=3 and type(remaining) is int and remaining>0 and not any(c//9==s['dingque_suit'] for c in hand):
            expected.append({'type':'gang','tile':t,'kind':'ming'})
        kind='meld_response'
    elif 'discard' in types:
        if len(hand)+3*mk!=14 or s.get('is_my_turn') is not True or not V.legal_suits(hand,s):return []
        expected=[{'type':'discard','tile':t} for t in sorted(set(hand))]
        if 'gang' in available and s.get('has_drawn') is True and type(remaining) is int and remaining>0:
            expected += [{'type':'gang','tile':t,'kind':'an'} for t,n in sorted(Counter(hand).items()) if n==4]
            expected += [{'type':'gang','tile':code(m['tiles'][0]),'kind':'bu'} for m in s['melds'] if len(m['tiles'])==3 and code(m['tiles'][0]) in hand]
        kind='own_kong' if any(a['type']=='gang' for a in expected) else 'discard_ev'
        if kind=='discard_ev':
            def shanten(t):
                h=list(hand);h.remove(t);return V.E.xiangting(h,mk)
            if max(shanten(a['tile']) for a in expected)<=0:return []
    else:return []
    if len(pool)<2 or any(not valid_action(a,kind) for a in pool) or pool_digest(pool)!=pool_digest(expected):
        raise ValueError('complete legal public candidate pool required')
    return pool


class JointResearchSelector:
    def __init__(self,model,strength=0.,*,enabled=False,simulate_manual_choices=False):
        if type(strength) not in (int,float) or not 0<=strength<=1:raise ValueError('bounded research strength required')
        self.model=model;self.strength=strength;self.enabled=enabled;self.simulate_manual_choices=simulate_manual_choices
        self.identity=None;self.hand_seen=set();self.passed=set()

    def reset_history(self):
        self.identity=None;self.hand_seen.clear();self.passed.clear()

    def select(self,obs,legal,baseline,*,manual_plan=None):
        if not self.enabled or self.strength==0:return {'action':baseline,'status':'disabled'}
        state=obs.get('state') or {};actor=state.get('my_index');round_id=state.get('round_number');room=obs.get('room')
        identity=(str(room),round_id,actor) if room is not None and type(round_id) is int and round_id>=0 and type(actor) is int and actor in range(4) else None
        if identity!=self.identity:self.reset_history();self.identity=identity
        available=set(obs.get('available') or [])
        if identity is not None and available=={'huanpai'} and legal and all(a.get('type')=='huanpai' for a in legal) and baseline.get('type')=='huanpai':
            self.hand_seen.add(actor);self.passed.discard(actor)
        if not isinstance(manual_plan,dict) or manual_plan.get('mode')!='auto':return {'action':baseline,'status':'manual_plan_or_unknown'}
        scope=self.model.get('context') or {}
        h=hashlib.sha256(json.dumps(state.get('room_options') or {},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if str(room)!=scope.get('room') or h!=scope.get('options_sha256') or state.get('passed_win_rule')!=scope.get('passed_win_rule'):
            return {'action':baseline,'status':'unsupported_rule_context'}
        try:
            pool=public_pool(obs,legal);base=canonical(baseline)
            if not pool or base not in pool:return {'action':baseline,'status':'outside_training_scope'}
            ron={a['type'] for a in pool}=={'hu','guo'}
            if ron and (actor not in self.hand_seen or actor in self.passed):
                return {'action':baseline if self.simulate_manual_choices else None,'status':'unknown_or_consumed_pass_history','requires_manual_confirmation':True}
            vectors=[F.features(obs,a) for a in pool];base_index=pool.index(base)
            scores=R.predict_pool(self.model,vectors,baseline_index=base_index)
            best=max(range(len(pool)),key=lambda i:scores[i]);preferred=pool[best] if scores[best]>1e-10 else base
            token=hashlib.sha256(json.dumps({'x':vectors,'actions':pool,'baseline':base},sort_keys=True,separators=(',',':')).encode()).digest()
            selected=preferred if int.from_bytes(token[:8],'big')/(2**64)<self.strength else base
            advice={'preferred_action':selected,'unmixed_preferred_action':preferred,'scores':scores,'pool':pool,
                'scope':'simulated native-relative score; not certified live monetary EV'}
            if ron and not self.simulate_manual_choices:return dict(advice,action=None,status='manual_ron_advice',requires_manual_confirmation=True)
            if ron and selected['type']=='guo':self.passed.add(actor)
            return dict(advice,action=next(a for a in legal if canonical(a)==selected),status='offline_research_choice')
        except (ValueError,TypeError,KeyError,ArithmeticError):return {'action':baseline,'status':'whole_pool_fallback'}

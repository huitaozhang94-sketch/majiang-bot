"""Disabled-by-default research selection; ron advice is manual by default."""
import copy
import hashlib
import json
from pathlib import Path
import sys
from . import terminal_features as F,terminal_return_model as R
from .public_win_search import _canonical_state


def canonical_action(action):
    result=dict(action)
    if result.get('type')=='pass':result['type']='guo'
    return result


def public_pool(obs,legal):
    """Build candidate pool from only own known hand, stock and legal menu."""
    actions=[canonical_action(a) for a in legal]
    types={a['type'] for a in actions}
    if 'zimo' in types:return []
    if {'hu','guo'}<=types:return [{'type':'hu'},{'type':'guo'}]
    if 'discard' not in types:return []
    for folder in ('engine','srv'):
        path=str(Path(__file__).resolve().parents[1]/folder)
        if path not in sys.path:sys.path.insert(0,path)
    import decision_value as V
    import public_feasibility as PF
    from tile_state import tile_code
    raw=obs.get('state') or {}
    if F.FORBIDDEN & (set(raw)|set(obs)):raise ValueError('non-public model input')
    s=_canonical_state({'state':{k:copy.deepcopy(raw[k]) for k in F.PUBLIC_FIELDS if k in raw}})
    hand=[tile_code(t) for t in s.get('hand',[])];mk=len(s.get('melds',[]))
    if (None in hand or len(hand)+3*mk!=14 or s.get('is_my_turn') is not True
            or s.get('dingque_suit') not in (0,1,2) or not V.legal_suits(hand,s)):
        return []
    evidence=PF.inventory_evidence(s,s.get('my_index'))
    if not evidence['verified']:raise ValueError('unverified public stock')
    pool=[]
    for a in actions:
        if a['type']!='discard':continue
        c=a.get('tile')
        if c not in hand:raise ValueError('legal proposal absent from public hand')
        rest=list(hand);rest.remove(c)
        if any(t//9!=s['dingque_suit'] and evidence['counts'].get(t,0)<4 and V.E.is_hu(rest+[t],mk) for t in range(27)):
            pool.append(a)
    return pool if len(pool)>=2 else []


class ResearchSelector:
    def __init__(self,model,strength=0.,*,enabled=False,simulate_manual_choices=False):
        if type(strength) not in (int,float) or not 0<=strength<=1:raise ValueError('bounded public mixture required')
        self.model=model;self.strength=strength;self.enabled=enabled
        self.simulate_manual_choices=simulate_manual_choices
        self.hand_seen=set();self.passed=set();self.identity=None

    def reset_history(self):
        """Caller must also use this for reconnect/gap with unchanged hand IDs."""
        self.hand_seen.clear();self.passed.clear();self.identity=None

    def select(self,obs,legal,baseline):
        state=obs.get('state') or {};actor=state.get('my_index');round_number=state.get('round_number')
        available=set(obs.get('available') or []);room=obs.get('room')
        identity=((str(room),round_number,actor) if room is not None and type(round_number) is int
                  and round_number>=0 and type(actor) is int and actor in range(4) else None)
        if identity!=self.identity:
            self.reset_history();self.identity=identity
        if (identity is not None and available=={'huanpai'} and legal
                and all(a.get('type')=='huanpai' for a in legal) and baseline.get('type')=='huanpai'):
            self.hand_seen.add(actor);self.passed.discard(actor)
        if not self.enabled or self.strength==0:
            return {'action':baseline,'status':'disabled'}
        scope=self.model.get('context') or {}
        sha=hashlib.sha256(json.dumps(state.get('room_options') or {},sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if (str(obs.get('room'))!=scope.get('room') or sha!=scope.get('options_sha256')
                or state.get('passed_win_rule')!=scope.get('passed_win_rule')):
            return {'action':baseline,'status':'unsupported_rule_context'}
        try:
            pool=public_pool(obs,legal);base=canonical_action(baseline)
            if not pool or base not in pool:return {'action':baseline,'status':'outside_ready_or_ron_scope'}
            ron=pool[0]['type']=='hu'
            if ron and actor not in self.hand_seen:
                return {'action':None if not self.simulate_manual_choices else baseline,
                        'status':'unknown_own_pass_history','requires_manual_confirmation':True}
            if ron and actor in self.passed:
                return {'action':None if not self.simulate_manual_choices else baseline,
                        'status':'one_learned_pass_limit','requires_manual_confirmation':True}
            vectors=[F.features(obs,a) for a in pool]
            scores=R.predict_pool(self.model,vectors);index=pool.index(base);best=max(range(len(pool)),key=lambda i:scores[i])
            preferred=pool[best] if scores[best]>scores[index]+1e-10 else base
            token=hashlib.sha256(json.dumps({'x':vectors,'actions':pool,'baseline':base},sort_keys=True,separators=(',',':')).encode()).digest()
            selected=preferred if int.from_bytes(token[:8],'big')/(2**64)<self.strength else base
            result={'preferred_action':selected,'unmixed_preferred_action':preferred,'scores':scores,'pool':pool,
                    'relative_advantage_over_baseline':max(scores)-scores[index],
                    'selected_advantage_over_baseline':scores[pool.index(selected)]-scores[index],
                    'scope':'simulator-trained full-continuation relative return, not certified live EV'}
            if ron and not self.simulate_manual_choices:
                return dict(result,action=None,status='manual_ron_advice',requires_manual_confirmation=True)
            action=next(a for a in legal if canonical_action(a)==selected)
            if ron and selected['type']=='guo':self.passed.add(actor)
            return dict(result,action=action,status='simulated_advice_applied' if ron else 'research_ready_choice')
        except (ValueError,TypeError,KeyError,ArithmeticError):
            # An unsupported alternative invalidates the entire comparison.
            return {'action':baseline,'status':'whole_pool_fallback'}

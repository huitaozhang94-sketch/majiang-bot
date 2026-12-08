import copy
import hashlib
import json
import threading
from collections import OrderedDict
from training import confirmed_ron_budget as B
from training.public_win_search import _canonical_state
import room_rules as RR


class ManualCashAdvice:
    def __init__(self,core,model,expected_source,decider):
        self.core=core;self.model=copy.deepcopy(model);self.source=expected_source;self.decider=decider
        self.lock=threading.RLock();self.hands=OrderedDict()

    def __call__(self,body):
        response=self.core(body)
        try:
            return self.enrich(body,response)
        except Exception:
            return response

    def enrich(self,body,response):
        state=body.get('state') or {};plan=body.get('manual_plan') or {};available=set(body.get('available') or [])
        scope=plan.get('scope_id');generation=plan.get('generation');seat=state.get('my_index')
        if not isinstance(scope,str) or not scope or type(generation) is not int or type(seat) is not int or seat not in range(4):return response
        key=hashlib.sha256(json.dumps([body.get('device_id'),scope,seat,bool(body.get('diagnostic'))]).encode()).hexdigest()
        opening=bool(available&{'huanpai','dingque','dingquewan','dingquetong','dingquetiao'})
        progress=sum(len(x or []) for x in (state.get('discards') or {}).values())
        with self.lock:
            entry=self.hands.get(key)
            if entry is None:
                entry={'started':opening,'generation':generation,'progress':progress,'offer':None,'advice':None,'finished':False}
                self.hands[key]=entry
                if len(self.hands)>256:self.hands.popitem(last=False)
            if generation<entry['generation'] or progress<entry['progress']:return response
            if generation!=entry['generation']:entry['finished']=True
            entry['progress']=progress
            if state.get('game_over') or seat in (state.get('won_players') or []):entry['finished']=True
            if not entry['started'] or entry['finished'] or opening:return response
            if response.get('action_type')!='hu' or state.get('is_my_turn') is not False:return response
            canonical_available={'guo' if x=='pass' else 'hu' if x=='tang' else x for x in available}
            if not {'hu','guo'}<=canonical_available:return response
            token=hashlib.sha256(json.dumps([state.get('hand'),state.get('melds'),state.get('river'),state.get('discards'),state.get('current_tile'),state.get('pending_tile')],sort_keys=True).encode()).hexdigest()
            if entry['offer'] is not None and token!=entry['offer']:
                entry['finished']=True;return response
            entry['offer']=token
            if str(body.get('room'))!='178644' or RR.fingerprint(state.get('room_options') or {})!=RR.RULES_SHA256:return response
            projected=copy.deepcopy(state);hand=self.decider.hand_from_state(projected);mk=len(projected.get('melds') or [])
            if len(hand)+3*mk!=13:return response
            tile,_=self.decider._offered_tile(projected,canonical_available,hand,mk)
            if tile is None or not self.decider.E.is_hu(hand+[tile],mk) or not self.decider._hu_suits_ok(hand,projected,extra=tile):return response
            existing=self.decider.tile_to_engine(projected.get('current_tile'))
            if existing is not None and existing!=tile:return response
            suit,rank=self.decider.engine_to_tile(tile);projected['pending_tile']={'suit':suit,'rank':rank}
            projected['passed_win_rule']=B.PASSED_RULE;projected['response_semantics']=B.RESPONSE_SEMANTICS
            obs={'state':_canonical_state({'state':projected}),'available':sorted(canonical_available),'room':body.get('room')}
            advice=B.recommend(obs,[{'type':'hu'},{'type':'guo'}],{'type':'hu'},self.model,
                expected_source=self.source,controls=body,manual_plan=plan)
            if not advice['applicable']:return response
            entry['offer']=token;entry['advice']=advice
            result=copy.deepcopy(response);analysis=result.setdefault('analysis',{})
            chosen=advice['suggested_action']['type'];delta=advice['predicted_future_cash_delta']
            text=('净分辅助建议：考虑过；当前仍可确认胡。' if chosen=='guo' else '净分辅助建议：接当前这张胡牌。')
            text+=f'\n继续打相对现在胡的模拟净分差估计 {delta:+.2f}；胡／过由您确认。'
            text+='\n过胡后加番才可再接炮；本次点过同时放弃胡、碰、杠。未见张包含对手暗手，不能直接当作可摸概率。'
            analysis['win_cash_advice']=dict(advice,evidence='128局同批少亏15分，整体尚未盈利；仅3局改变选择',source=self.source)
            analysis['explanation']=text+'\n\n'+str(analysis.get('explanation') or '')
            # Keep the validated Hu action so both existing human confirmation
            # buttons and every native execution permission remain intact.
            return result

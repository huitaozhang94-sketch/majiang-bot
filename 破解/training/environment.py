"""Seeded four-player Sichuan blood-battle training environment.

Physical winning discards remain in the source river (one tile even for multi-ron).
Robbed added-kong tiles enter that river; winning hands retain 13 concealed tiles.
The internal discards lists hold physical tiles; discard_history records every
ordinary discard, including tiles later claimed into exposed melds. Public
observations expose history as discards and physical tiles separately as river.
Exchange direction is seeded 1/2/3; selections are committed simultaneously.
Experimental settlement: huazhu pays all non-huazhu seats; non-ready players
pay each remaining ready player its maximum structural waiting value. Kong
refund applies to non-ready, nonwinning recipients at exhaustive draw.
"""
from collections import Counter
from itertools import combinations
import copy
import random
from engine.mj_engine import is_hu, calc_fan, EXTRA_FAN
from .rules import (RulesConfig, ProfitRulesConfig, PENG_CLEARING_PROFILE,
                    OBSERVED_FRIEND_PROFILES, OBSERVED_FRIEND_CLEAR16_PROFILE)


def tile(t):
    return {'suit': t//9, 'rank': t%9+1}


class BloodBattleEnv:
    def __init__(self, seed=0, rules=None, dealer=None):
        if isinstance(rules,dict):
            config=ProfitRulesConfig if 'passed_win' in rules else RulesConfig
            self.rules=config(**rules)
        else:self.rules=rules or RulesConfig()
        self.rules_fingerprint = self.rules.fingerprint()
        self.reset(seed,dealer=dealer)

    def _observed_friend(self):
        return self.rules.profile in OBSERVED_FRIEND_PROFILES

    def reset(self, seed=0, dealer=None):
        observed=self._observed_friend()
        if dealer is not None and (not observed or type(dealer) is not int or dealer not in range(4)):
            raise ValueError('Explicit dealer must be 0..3 and requires an observed-friend profile')
        self.rng=random.Random(seed)
        self.wall=[t for t in range(27) for _ in range(4)]
        self.rng.shuffle(self.wall)
        self.hands=[sorted([self.wall.pop() for _ in range(13)]) for _ in range(4)]
        if observed:
            self.dealer_index=seed%4 if dealer is None else dealer
            self.hands[self.dealer_index].append(self.wall.pop())
            self.hands[self.dealer_index].sort()
            self.opening_dealer_turn=False
            self.last_draw_tile=None; self.last_draw_player=None
        self.melds=[[] for _ in range(4)]
        self.meld_kinds=[[] for _ in range(4)]
        self.discards=[[] for _ in range(4)]
        self.discard_history=[[] for _ in range(4)]
        self.dingque=[None]*4
        self.scores=[0]*4
        self.winners=[]; self.events=[]; self.ledger=[]
        self.exchange_direction=self.rng.choice([1,2,3])
        self.exchange_choices=[]
        self.current_player=0; self.stage='huanpai'; self.terminal=False
        self.pending=None; self.responses=[]; self.ron_winners=[]
        self.kong_payments=[]; self.last_kong=None; self.drawn=False
        self.passed_win_values=[None]*4
        return self.observe()

    def _active(self):
        return [p for p in range(4) if p not in self.winners]

    def _next(self,p):
        return next((p+i)%4 for i in range(1,5) if (p+i)%4 not in self.winners)

    def _clean(self,p, hand=None):
        cards=self.hands[p] if hand is None else hand
        allcards=cards+[t for m in self.melds[p] for t in m]
        return self.dingque[p] is not None and all(t//9 != self.dingque[p] for t in allcards) and len({t//9 for t in allcards})<=2

    def _can_hu(self,p,extra=None):
        cards=self.hands[p]+([] if extra is None else [extra])
        return self._clean(p,cards) and is_hu(cards,len(self.melds[p]))

    def legal_actions(self):
        if self.terminal: return []
        p=self.current_player; h=self.hands[p]
        if self.stage=='huanpai':
            return [{'type':'huanpai','tiles':list(c)} for c in sorted(set(c for s in range(3) for c in combinations([t for t in h if t//9==s],3)))]
        if self.stage=='dingque': return [{'type':'dingque','suit':s} for s in range(3)]
        if self.stage=='hu_response': return [{'type':'hu'},{'type':'guo'}]
        if self.stage=='meld_response':
            t=self.pending['tile']; a=[{'type':'peng','tile':t}]
            # The new profile certifies the observed peng menu. Kong while
            # still clearing a lack remains outside this correction's evidence.
            if h.count(t)>=3 and self.wall and not any(x//9==self.dingque[p] for x in h):
                a.append({'type':'gang','tile':t,'kind':'ming'})
            return a+[{'type':'guo'}]
        forced=sorted({t for t in h if t//9==self.dingque[p]})
        a=[{'type':'discard','tile':t} for t in (forced or sorted(set(h)))]
        if not forced:
            if self.drawn and self._can_hu(p): a.append({'type':'zimo'})
            if self.drawn and self.wall:
                a.extend({'type':'gang','tile':t,'kind':'an'} for t in sorted(set(h)) if h.count(t)==4)
                a.extend({'type':'gang','tile':m[0],'kind':'bu'} for m in self.melds[p] if len(m)==3 and m[0] in h)
        return a

    def observe(self,seat=None):
        p=self.current_player if seat is None else seat
        actions=self.legal_actions() if p==self.current_player else []
        result={'state':{'hand':[tile(t) for t in self.hands[p]],
            'melds':[[tile(t) for t in m] for m in self.melds[p]],
            'meld_kinds':list(self.meld_kinds[p]),
            'opponent_meld_kinds':[list(ks) for ks in self.meld_kinds],
            'pending_source':self.pending['source'] if self.pending else None,
            'discards':[[tile(t) for t in h] for h in self.discard_history],
            'river':[tile(t) for h in self.discards for t in h],
            'opponent_melds':[[[tile(t) for t in m] for m in ms] for ms in self.melds],
            'dingque':self.dingque[p], 'dingque_suits':list(self.dingque),
            'won_players':list(self.winners), 'remaining_tiles':len(self.wall),
            'is_my_turn':p==self.current_player and self.stage=='discard', 'my_index':p,
            'current_tile':tile(self.pending['tile']) if self.pending else None,
            'current_player':self.current_player, 'stage':self.stage,
            'scores':list(self.scores)},
            'available':list(dict.fromkeys(a['type'] for a in actions)), 'legal_actions':copy.deepcopy(actions)}
        if isinstance(self.rules,ProfitRulesConfig):
            offer=None
            win=next((a for a in actions if a['type'] in ('hu','zimo')),None)
            if win:
                zimo=win['type']=='zimo'
                value=self._value(p,None if zimo else self.pending['tile'],zimo,self._win_context(zimo))
                payers=len(self._active())-1 if zimo else 1
                offer={'kind':win['type'],'payment_per_payer':value,
                       'payers':payers,'total_income':value*payers}
            result['state'].update(win_offer=offer,passed_win_value=self.passed_win_values[p],
                                   passed_win_rule=self.rules.passed_win,has_drawn=self.drawn)
        if self._observed_friend():
            # "has_drawn" represents this actor's 14-equivalent action
            # eligibility. Initial dealer14 is distinguished explicitly from
            # a real draw and has no invented drawn tile identity.
            has_drawn=p==self.current_player and self.stage=='discard' and self.drawn
            result['state'].update(dealer_index=self.dealer_index,
                opening_dealer_turn=self.opening_dealer_turn,has_drawn=has_drawn,
                room_options=self._known_room_options(),
                pending_kind=self.pending['kind'] if self.pending else None)
            if has_drawn and self.last_draw_player==p and self.last_draw_tile is not None:
                result['state']['drawn_tile']=tile(self.last_draw_tile)
        return result

    def _known_room_options(self):
        """Public confirmed options; never encode the Qingdui hypothesis.

        The factory matches these native options. Explicit custom experiments
        with no native equivalent omit that field instead of claiming a false
        native value (e.g. separately toggled menqing and zhongzhang).
        """
        opts={'byDuiDuiHu2Fan':1,'byKaErTiao':0,'byHuJueZhangJiaFan':1,
              'byHaiDiLao':int(self.rules.haidi_bonus),'byCaGua':1}
        if self.rules.menqing_bonus==self.rules.zhongzhang_bonus:
            opts['byMenQingZhongZhang']=int(self.rules.menqing_bonus)
        cap=self.rules.max_multiplier
        if type(cap) is int and cap>0 and cap&(cap-1)==0:
            opts['byFengDing']=cap.bit_length()-1
        if self.rules.zimo_mode=='add_fan':opts['byZiMoJiaBei']=2
        return opts

    def _pay(self,payer,receiver,amount,reason):
        self.scores[payer]-=amount; self.scores[receiver]+=amount
        entry={'payer':payer,'receiver':receiver,'amount':amount,'reason':reason}
        self.ledger.append(entry); self.events.append({'type':'payment',**entry})

    def score_hand(self,p,extra=None,zimo=False,context=None):
        """Training-only correction; production engine remains unchanged.

        Evidence: 20261112 18:23 P0 retained menqing with concealed kong;
        zhongzhang awarded with pair7 and all tiles2-8. Remaining fan families
        still inherit the unverified engine. This is not room certification.
        """
        h=self.hands[p]+([] if extra is None else [extra])
        kwargs={}
        if self.rules.profile in OBSERVED_FRIEND_PROFILES:
            kwargs={'room_options':{'byDuiDuiHu2Fan':1,'byKaErTiao':0,'byHuJueZhangJiaFan':1},
                    'clear_duidui_multiplier':16 if self.rules.profile==OBSERVED_FRIEND_CLEAR16_PROFILE else 8}
        result=calc_fan(h,len(self.melds[p]),zimo=zimo,context=context,open_melds=self.melds[p],**kwargs)
        for bonus in ('门清','中张'):
            if bonus in result['types']:
                result['fan'] //= EXTRA_FAN[bonus]
                result['types'].remove(bonus)
        full=h+[t for m in self.melds[p] for t in m]
        concealed=(len(self.meld_kinds[p])==len(self.melds[p]) and all(k=='an' for k in self.meld_kinds[p]))
        if self.rules.menqing_bonus and concealed:
            result['fan']*=2; result['types'].append('门清')
        if self.rules.zhongzhang_bonus and full and all(1<=t%9<=7 for t in full):
            result['fan']*=2; result['types'].append('中张')
        result['name']='+'.join(result['types']) or '平胡'
        return result

    def _value(self,p,extra=None,zimo=False,context=None):
        value=self.score_hand(p,extra,zimo,context)['fan']
        if zimo and self.rules.zimo_mode=='add_fan':
            # User confirmed one extra fan. Cap amount/order remains an
            # experimental assumption until the full room rules are known.
            return self.rules.base_score*min(value*2,self.rules.max_multiplier)
        return self.rules.base_score*(min(value,self.rules.max_multiplier)+(self.rules.zimo_add if zimo else 0))

    def _draw(self,p,replacement=False):
        if len(self.winners)>=3: self._finish(False); return
        if not self.wall: self._finish(True); return
        self.current_player=p; drawn_tile=self.wall.pop(); self.hands[p].append(drawn_tile); self.hands[p].sort()
        if self._observed_friend():
            self.opening_dealer_turn=False
            self.last_draw_tile=drawn_tile; self.last_draw_player=p
        self.passed_win_values[p]=None
        self.stage='discard'; self.pending=None; self.drawn=True
        if not replacement: self.last_kong=None
        self.events.append({'type':'draw','player':p,'replacement':replacement})

    def _win(self,p,source=None):
        zimo=source is None
        ctx=self._win_context(zimo)
        value=self._value(p,None if zimo else self.pending['tile'],zimo,ctx)
        for payer in (self._active() if zimo else [source]):
            if payer!=p: self._pay(payer,p,value,'zimo' if zimo else 'hu')
        self.winners.append(p)
        self.events.append({'type':'hu','winner':p,'from':source,'zimo':zimo,'value':value})

    def _win_context(self,zimo):
        ctx={}
        if self.rules.kong_bonus and self.last_kong and (zimo or self.pending['kind']=='discard'):
            ctx['gang_shang']='hua' if zimo else 'pao'
        if self.pending and self.pending['kind']=='rob': ctx['qiang_gang']=True
        if self.rules.haidi_bonus and not self.wall: ctx['haidi']=True
        if self._observed_friend():
            t=None; public_copies=0
            if zimo:
                if (self.drawn and self.last_draw_player==self.current_player
                        and self.last_draw_tile is not None):
                    t=self.last_draw_tile
            elif self.pending and self.pending['kind']=='discard':
                t=self.pending['tile']
            if t is not None:
                public_copies=sum(h.count(t) for h in self.discards)
                public_copies+=sum(m.count(t) for ms in self.melds for m in ms)
                if public_copies==(3 if zimo else 4):ctx['juezhang']=True
        return ctx

    def _ron_allowed(self,p,t):
        if not self._can_hu(p,t):return False
        mode=getattr(self.rules,'passed_win','none');threshold=self.passed_win_values[p]
        if mode=='none' or threshold is None:return True
        return mode=='higher_until_draw' and self._value(p,t,False,self._win_context(False))>threshold

    def _record_passed_win(self,p,zimo=False):
        if getattr(self.rules,'passed_win','none')=='none':return
        # Compare ron with ron per-payer values; selfdraw bonus is not a ron fan.
        value=self._value(p,None if zimo else self.pending['tile'],False,
                          {} if zimo else self._win_context(False))
        self.passed_win_values[p]=max(value,self.passed_win_values[p] or 0)

    def _start_responses(self,source,t,kind='discard'):
        self.pending={'source':source,'tile':t,'kind':kind}
        self.ron_winners=[]
        order=[(source+i)%4 for i in range(1,4) if (source+i)%4 not in self.winners]
        self.responses=[p for p in order if self._ron_allowed(p,t)]
        if kind=='rob' and not self.rules.rob_kong: self.responses=[]
        if self.responses:
            self.stage='hu_response'; self.current_player=self.responses.pop(0)
        else: self._after_hu()

    def _after_hu(self):
        source=self.pending['source']; t=self.pending['tile']; kind=self.pending['kind']
        if self.ron_winners:
            if kind=='rob': self.hands[source].remove(t); self.discards[source].append(t)
            if self.rules.call_transfer and self.last_kong and kind=='discard':
                total=sum(e['amount'] for e in self.last_kong['payments'])
                for p in self.ron_winners: self._pay(source,p,total,'call_transfer')
            self._draw(self._next(source)); return
        if kind=='rob': self._kong(source,t,'bu'); return
        self.responses=[(source+i)%4 for i in range(1,4) if self._peng_response_allowed((source+i)%4,t)]
        self._next_meld()

    def _peng_response_allowed(self,p,t):
        return (p not in self.winners and self.dingque[p]!=t//9 and self.hands[p].count(t)>=2
                and (self.rules.profile in (PENG_CLEARING_PROFILE,)+OBSERVED_FRIEND_PROFILES
                     or not any(x//9==self.dingque[p] for x in self.hands[p])))

    def _next_meld(self):
        if self.responses: self.current_player=self.responses.pop(0); self.stage='meld_response'
        else: self._draw(self._next(self.pending['source']))

    def _kong(self,p,t,kind):
        start=len(self.ledger)
        if kind=='bu':
            self.hands[p].remove(t)
            idx=next(i for i,m in enumerate(self.melds[p]) if len(m)==3 and m[0]==t)
            self.melds[p][idx].append(t)
            self.meld_kinds[p][idx]='bu'
        else:
            for _ in range(3 if kind=='ming' else 4): self.hands[p].remove(t)
            self.melds[p].append([t]*4)
            self.meld_kinds[p].append(kind)
            if kind=='ming': self.discards[self.pending['source']].pop()
        if kind=='ming' and self._observed_friend():
            for q in self._active():
                if q!=p:self._pay(q,p,self.rules.base_score*(2 if q==self.pending['source'] else 1),'kong')
        else:
            payers=[self.pending['source']] if kind=='ming' else [q for q in self._active() if q!=p]
            for q in payers: self._pay(q,p,self.rules.base_score*(2 if kind in ('an','ming') else 1),'kong')
        payments=self.ledger[start:]
        self.kong_payments.extend(payments)
        self.last_kong={'player':p,'payments':payments}
        self.events.append({'type':'gang','player':p,'tile':t,'kind':kind})
        self._draw(p,True)

    def step(self,action):
        if action not in self.legal_actions(): raise ValueError('Illegal action')
        p=self.current_player; typ=action['type']
        if self.stage=='hu_response' and typ=='guo':self._record_passed_win(p)
        if (getattr(self.rules,'passed_win','none')!='none' and self.stage=='discard'
                and typ!='zimo' and self.drawn and self._can_hu(p)):
            self._record_passed_win(p,zimo=True)
        self.events.append({'type':'action','player':p,'action':copy.deepcopy(action)})
        if typ=='huanpai':
            self.exchange_choices.append(list(action['tiles']))
            if p<3: self.current_player+=1
            else:
                for q in range(4):
                    for t in self.exchange_choices[q]: self.hands[q].remove(t)
                for q in range(4): self.hands[(q+self.exchange_direction)%4].extend(self.exchange_choices[q])
                for h in self.hands: h.sort()
                self.current_player=0; self.stage='dingque'
        elif typ=='dingque':
            self.dingque[p]=action['suit']
            if p<3: self.current_player+=1
            elif self._observed_friend():
                self.current_player=self.dealer_index; self.stage='discard'
                self.opening_dealer_turn=True; self.drawn=True
            else: self._draw(0)
        elif typ=='discard':
            t=action['tile']; self.hands[p].remove(t); self.discards[p].append(t); self.drawn=False
            if self._observed_friend():self.opening_dealer_turn=False
            self.discard_history[p].append(t)
            self.events.append({'type':'discard','player':p,'tile':t})
            self._start_responses(p,t)
        elif typ=='zimo': self._win(p); self._draw(self._next(p))
        elif self.stage=='hu_response':
            if typ=='hu': self._win(p,self.pending['source']); self.ron_winners.append(p)
            if self.responses: self.current_player=self.responses.pop(0)
            else: self._after_hu()
        elif typ=='guo': self._next_meld()
        elif typ=='peng':
            t=action['tile']; self.hands[p].remove(t); self.hands[p].remove(t)
            self.discards[self.pending['source']].pop(); self.melds[p].append([t]*3)
            self.meld_kinds[p].append('peng')
            self.pending=None; self.stage='discard'; self.drawn=False; self.last_kong=None
            if self._observed_friend():self.opening_dealer_turn=False
        elif typ=='gang':
            if action['kind']=='bu': self._start_responses(p,action['tile'],'rob')
            else: self._kong(p,action['tile'],action['kind'])
        return self.observe()

    def _finish(self,exhaustive):
        self.terminal=True; self.stage='terminal'; self.pending=None
        if exhaustive:
            active=self._active()
            pigs=[p for p in active if not self._clean(p)]
            ready={}
            for p in active:
                if p in pigs: continue
                waits=[t for t in range(27) if self.hands[p].count(t)+sum(m.count(t) for m in self.melds[p])<4 and self._can_hu(p,t)]
                if waits: ready[p]=max(self._value(p,t) for t in waits)
            if self.rules.cha_huazhu:
                for p in pigs:
                    for q in range(4):
                        if q not in pigs: self._pay(p,q,self.rules.base_score*self.rules.max_multiplier,'huazhu')
            if self.rules.cha_dajiao:
                for p in active:
                    if p not in pigs and p not in ready:
                        for q,value in ready.items(): self._pay(p,q,value,'dajiao')
            if self.rules.tuishui:
                for e in self.kong_payments:
                    if e['receiver'] in active and e['receiver'] not in ready:
                        self._pay(e['receiver'],e['payer'],e['amount'],'tuishui')
        self.events.append({'type':'terminal','exhaustive':exhaustive,'scores':list(self.scores)})

    def assert_invariants(self):
        cards=list(self.wall)
        for p in range(4):
            cards.extend(self.hands[p]); cards.extend(self.discards[p])
            for m in self.melds[p]: cards.extend(m)
        assert Counter(cards)==Counter({t:4 for t in range(27)}),'Physical tile conservation failed'
        assert sum(self.scores)==0,'Score conservation failed'
        assert len(set(self.winners))==len(self.winners)
        expected=[0]*4
        for e in self.ledger: expected[e['payer']]-=e['amount']; expected[e['receiver']]+=e['amount']
        assert expected==self.scores,'Ledger mismatch'
        return True


"""Confirmed one-button Guo: reject Hu and melds for the same offered tile.

Private response bookkeeping never enters the observation. Only the known
room's constant response semantics is public. Old staged environments remain
unchanged so past labels cannot silently acquire new meaning.
"""
from .confirmed_pass_environment import RULES,PASSED_WIN
from .net_environment import NetBloodBattleEnv

RESPONSE_SEMANTICS='combined_hu_peng_gang_pass_v1'


class CombinedPassEnvironment(NetBloodBattleEnv):
    def reset(self,*args,**kwargs):
        self._combined_pass_seats=set()
        return super().reset(*args,**kwargs)

    def _start_responses(self,source,t,kind='discard'):
        self._combined_pass_seats=set()
        return super()._start_responses(source,t,kind)

    def _peng_response_allowed(self,p,t):
        return p not in self._combined_pass_seats and super()._peng_response_allowed(p,t)

    def step(self,action):
        if self.stage=='hu_response' and action=={'type':'guo'}:
            if action not in self.legal_actions():raise ValueError('legal combined pass required')
            self._combined_pass_seats.add(self.current_player)
        return super().step(action)

    def observe(self,seat=None):
        result=super().observe(seat)
        result['state']['response_semantics']=RESPONSE_SEMANTICS
        return result


def environment(seed):
    return CombinedPassEnvironment(seed,rules=RULES)

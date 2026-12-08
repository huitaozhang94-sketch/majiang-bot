"""Frozen installed hero policy for factual play and complete continuations.

Peers continue with the recorded Native1 policy. This stateless actor lets a
collector evaluate alternatives under the same future policy as its baseline.
It does not train a model, install live advice or confirm a human Hu decision.
"""
import copy

from . import evening_action_features as F,evening_action_model as M


class FrozenIncumbentPolicy:
    def __init__(self,native,model,*,hero,features=None):
        if type(hero) is not int or hero not in range(4):
            raise ValueError('Explicit hero seat required')
        M._coefficients(model)
        self.native=native
        self.hero=hero
        self._model=copy.deepcopy(model)
        self._features=features

    def model_copy(self):return copy.deepcopy(self._model)

    def __call__(self,public,legal):
        baseline=self.native(public,legal)
        if baseline not in legal:raise ValueError('Frozen native actor returned an illegal action')
        state=public['state'];actor=state.get('my_index')
        if type(actor) is not int or actor not in range(4):raise ValueError('Authoritative current actor required')
        if (actor!=self.hero or state.get('stage')!='discard' or state.get('is_my_turn') is not True
                or len(legal)<2 or any(a['type'] not in ('discard','gang') for a in legal)):
            return baseline
        vectors=[(self._features or F.features)(public,a) for a in legal]
        scores=M.predict_pool(self._model,vectors,baseline_index=legal.index(baseline))
        best=max(range(len(scores)),key=scores.__getitem__)
        return legal[best] if scores[best]>1e-10 else baseline

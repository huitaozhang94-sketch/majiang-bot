"""Staged tree-policy adapter; no startup hook and no game-window input."""
from collections import OrderedDict
import copy
import threading

from .evening_own_actions import OwnTurnCashAdvice


class TreeOwnTurnCashAdvice(OwnTurnCashAdvice):
    """Keep the established native execution and consent contract unchanged."""

    def __init__(self,core,model,decider,producer_source,fitting_source):
        from training import evening_action_features as features,evening_action_tree as learner
        from training.recorded_native_profile import CONTROLS
        learner.validate(model)
        if (model.get('training_provenance',{}).get('collector_source_sha256')!=producer_source
                or not isinstance(fitting_source,str) or not fitting_source
                or model.get('source_sha256')!=fitting_source):
            raise ValueError('Tree collector or fitting source differs from its release')
        self.core,self.decider=core,decider
        self.features,self.learner=features,learner
        self.model,self.controls=copy.deepcopy(model),copy.deepcopy(CONTROLS)
        self.lock=threading.RLock()
        self.pending=OrderedDict()

    def rank(self,observation,legal,baseline):
        vectors=[self.features.features(observation,action) for action in legal]
        scores=self.learner.predict_pool(self.model,vectors,baseline_index=legal.index(baseline))
        best=max(range(len(legal)),key=scores.__getitem__)
        chosen=legal[best] if scores[best]>0 else baseline
        return copy.deepcopy(chosen),scores

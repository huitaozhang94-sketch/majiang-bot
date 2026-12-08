"""Offline paired cash improvement anchored to an exact frozen incumbent.

The outer model kind deliberately differs from the raw-Native residual model.
Labels must follow this same incumbent through every complete continuation.
No live service imports or enables this experimental policy.
"""
import copy
import hashlib
import json

from . import evening_action_features as F,evening_action_model as M
from .frozen_incumbent_policy import FrozenIncumbentPolicy


KIND='incumbent-relative-paired-terminal-cash-ridge-v1'
POLICY='frozen-installed-hero-native1-peers-complete-future-v1'
ANCHOR='exact_frozen_incumbent_choice'


def reference(text,digest):
    if (not isinstance(text,str) or not isinstance(digest,str)
            or hashlib.sha256(text.encode('utf8')).hexdigest()!=digest):
        raise ValueError('Exact frozen incumbent JSON and SHA256 required')
    model=json.loads(text)
    M._coefficients(model)
    return model


def validate_rows(rows,digest):
    if (not isinstance(rows,list) or not rows or any(not isinstance(row,dict)
            or row.get('reference_model_sha256')!=digest
            or row.get('continuation_policy')!=POLICY
            or row.get('baseline_for_labels')!=POLICY for row in rows)):
        raise ValueError('New complete incumbent-continuation rows required')
    return M.arrays(rows)


def validate(model):
    if (not isinstance(model,dict) or model.get('kind')!=KIND
            or model.get('baseline_anchor')!=ANCHOR
            or model.get('continuation_policy')!=POLICY
            or model.get('baseline_for_labels')!=POLICY):
        raise ValueError('Incumbent-relative cash model required')
    incumbent=reference(model.get('reference_model_json'),model.get('reference_model_sha256'))
    # Reuse the established numerical representation only after checking the
    # outer policy binding. A legacy loader rejects the distinct outer kind.
    residual=dict(model,kind=M.KIND)
    M._coefficients(residual)
    return incumbent,residual


def fit(rows,*,reference_json,reference_sha256,l2=100.):
    reference(reference_json,reference_sha256)
    validate_rows(rows,reference_sha256)
    result=M.fit(rows,l2=l2)
    result.update(kind=KIND,baseline_anchor=ANCHOR,continuation_policy=POLICY,
        baseline_for_labels=POLICY,reference_model_json=reference_json,
        reference_model_sha256=reference_sha256,
        decision_rule='strictly positive predicted cash delta; ties retain incumbent',
        production_enabled=False,real_room_profit_proven=False)
    validate(result)
    return result


def predict_pool(model,vectors,*,baseline_index):
    _,residual=validate(model)
    return M.predict_pool(residual,vectors,baseline_index=baseline_index)


def selected_index(scores,baseline_index):
    best=max(range(len(scores)),key=scores.__getitem__)
    return best if scores[best]>0 else baseline_index


class IncumbentImprovementPolicy:
    def __init__(self,native,model,*,hero,features=None,record=False):
        incumbent,residual=validate(model)
        self._incumbent=FrozenIncumbentPolicy(native,incumbent,hero=hero,features=features)
        self._residual=copy.deepcopy(residual)
        self.hero=hero
        self.features=features or F.features
        self.record=record
        self.decisions=[]

    def reset(self):self.decisions=[]

    def __call__(self,public,legal):
        incumbent=self._incumbent(public,legal)
        state=public['state']
        if (state['my_index']!=self.hero or state.get('stage')!='discard'
                or state.get('is_my_turn') is not True or len(legal)<2
                or any(a['type'] not in ('discard','gang') for a in legal)):
            return incumbent
        vectors=[self.features(public,action) for action in legal]
        baseline_index=legal.index(incumbent)
        scores=M.predict_pool(self._residual,vectors,baseline_index=baseline_index)
        chosen=selected_index(scores,baseline_index)
        if self.record:
            self.decisions.append(copy.deepcopy(dict(observation=public,pool=legal,vectors=vectors,
                baseline_action=incumbent,selected_action=legal[chosen],predictions=scores,
                baseline_index=baseline_index,selected_index=chosen)))
        return legal[chosen]

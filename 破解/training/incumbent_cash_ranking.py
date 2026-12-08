"""Offline cash-cost-weighted action ranking relative to a frozen incumbent.

Scores are ranking logits. They are neither expected points nor probabilities.
Every pair uses matched complete terminal cash, never unseen opponent features.
"""
import copy
from collections import Counter
import math

import numpy as np

from . import evening_action_features as F, evening_action_model as M
from . import incumbent_cash_improvement as I
from .frozen_incumbent_policy import FrozenIncumbentPolicy

KIND='incumbent-relative-paired-cash-ranking-v1'
POLICY=I.POLICY
ANCHOR=I.ANCHOR
SCORE='ranking_logits_not_cash_or_probabilities'
HEADS=['cash_cost_weighted_pairwise_rank']
reference=I.reference
validate_rows=I.validate_rows
selected_index=I.selected_index


def pair_arrays(rows,digest):
    features,_,_,groups=validate_rows(rows,digest)
    hands=Counter(hand for hand,_ in groups)
    count=sum(len(ids)*(len(ids)-1)//2 for ids in groups.values())
    x=[];positive=[];negative=[];weight=[];keys=[]
    for key,ids in groups.items():
        root_pairs=len(ids)*(len(ids)-1)//2
        balance=count/(len(hands)*hands[key[0]]*root_pairs)
        for pos,i in enumerate(ids):
            for j in ids[pos+1:]:
                cash=np.asarray(rows[j]['world_cash'],dtype=float)-rows[i]['world_cash']
                x.append(features[j]-features[i])
                positive.append(np.maximum(cash,0).mean())
                negative.append(np.maximum(-cash,0).mean())
                weight.append(balance);keys.append(key)
    return tuple(np.asarray(v,dtype=float) for v in (x,positive,negative,weight))+(keys,)


def loss_derivatives(theta,x,positive,negative,weight,l2):
    logits=x@theta
    total=positive+negative
    probability=np.exp(-np.logaddexp(0.,-logits))
    loss=float(np.sum(weight*(total*np.logaddexp(0.,logits)-positive*logits))+.5*l2*(theta@theta))
    gradient=x.T@(weight*(total*probability-positive))+l2*theta
    curvature=weight*total*probability*(1.-probability)
    hessian=x.T@(curvature[:,None]*x)+l2*np.eye(x.shape[1])
    return loss,gradient,hessian


def solve(x,positive,negative,weight,l2):
    theta=np.zeros(x.shape[1]);initial=None;converged=False
    for iteration in range(100):
        loss,gradient,hessian=loss_derivatives(theta,x,positive,negative,weight,l2)
        if not np.isfinite(loss) or not np.isfinite(gradient).all():
            raise ValueError('Finite cash-ranking optimization required')
        if initial is None:initial=loss
        if float(np.max(np.abs(gradient)))<=1e-7:
            converged=True;break
        step=np.linalg.solve(hessian,gradient);directional=float(gradient@step)
        rate=1.
        for _ in range(40):
            proposed=theta-rate*step
            new_loss,_,_=loss_derivatives(proposed,x,positive,negative,weight,l2)
            if np.isfinite(new_loss) and new_loss<=loss-1e-4*rate*directional:
                theta=proposed;break
            rate*=.5
        else:raise ValueError('Cash-ranking line search failed')
    if not converged:raise ValueError('Cash-ranking optimizer did not converge')
    return theta,dict(method='Newton_Armijo_all_weights_regularized',converged=True,
        iterations=iteration,initial_loss=initial,final_loss=loss,
        gradient_infinity_norm=float(np.max(np.abs(gradient))),tolerance=1e-7)


def fit(rows,*,reference_json,reference_sha256,l2=30.):
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:
        raise ValueError('Positive finite ranking regularization required')
    reference(reference_json,reference_sha256)
    x,p,n,w,keys=pair_arrays(rows,reference_sha256)
    coefficients,optimizer=solve(x,p,n,w,l2)
    groups={key for key in keys}
    model=dict(kind=KIND,label_semantics=M.LABEL,feature_version=F.FEATURE_VERSION,
        room_rules_sha256=F.RULES_SHA256,scoring_version=F.SCORING_VERSION,
        public_feature_names=list(F.FEATURE_NAMES),feature_names=list(M.FEATURE_NAMES),
        heads=list(HEADS),score_semantics=SCORE,weights=coefficients.tolist(),l2=l2,
        rows=len(rows),roots=len(groups),hands=len({r['hand_id'] for r in rows}),
        worlds_per_root=3,baseline_score=0.,baseline_anchor=ANCHOR,
        continuation_policy=POLICY,baseline_for_labels=POLICY,
        reference_model_json=reference_json,reference_model_sha256=reference_sha256,
        pairs=len(keys),zero_cost_pairs=int(np.sum(p+n==0)),
        weighting='equal_hands_equal_roots_equal_all_unordered_pairs',
        world_sampling='three_matched_slots_with_possible_repeats',
        decision_rule='strictly positive ranking logit; ties retain incumbent',
        optimizer=optimizer,production_enabled=False,real_room_profit_proven=False)
    validate(model)
    return model


def validate(model):
    if (not isinstance(model,dict) or model.get('kind')!=KIND
            or model.get('score_semantics')!=SCORE or model.get('heads')!=HEADS
            or model.get('baseline_anchor')!=ANCHOR
            or model.get('continuation_policy')!=POLICY or model.get('baseline_for_labels')!=POLICY):
        raise ValueError('Compatible incumbent cash-cost ranking model required')
    incumbent=reference(model.get('reference_model_json'),model.get('reference_model_sha256'))
    numerical=dict(model,kind=M.KIND,heads=['mean_future_cash_delta'])
    coefficients=M._coefficients(numerical)
    return incumbent,coefficients


def predict_pool(model,vectors,*,baseline_index):
    _,coefficients=validate(model)
    scores=M._residual_vectors(vectors,baseline_index)@coefficients
    scores[baseline_index]=0.
    if not np.isfinite(scores).all():raise ValueError('Finite action ranking scores required')
    return scores.tolist()


class IncumbentImprovementPolicy:
    def __init__(self,native,model,*,hero,features=None,record=False):
        incumbent,coefficients=validate(model)
        self._incumbent=FrozenIncumbentPolicy(native,incumbent,hero=hero,features=features)
        self._coefficients=coefficients.copy()
        self.hero=hero;self.features=features or F.features;self.record=record;self.decisions=[]

    def reset(self):self.decisions=[]

    def __call__(self,public,legal):
        incumbent=self._incumbent(public,legal);state=public['state']
        if (state['my_index']!=self.hero or state.get('stage')!='discard'
                or state.get('is_my_turn') is not True or len(legal)<2
                or any(a['type'] not in ('discard','gang') for a in legal)):
            return incumbent
        vectors=[self.features(public,action) for action in legal];anchor=legal.index(incumbent)
        scores=(M._residual_vectors(vectors,anchor)@self._coefficients).tolist()
        if not all(math.isfinite(s) for s in scores):raise ValueError('Finite action ranking scores required')
        chosen=selected_index(scores,anchor)
        if self.record:self.decisions.append(copy.deepcopy(dict(observation=public,pool=legal,
            vectors=vectors,baseline_index=anchor,selected_index=chosen,ranking_scores=scores,
            score_semantics=SCORE)))
        return legal[chosen]

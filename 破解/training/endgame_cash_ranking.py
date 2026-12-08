"""Ordinary-discard potential with explicit tail timing and wait availability."""
import math

import numpy as np

from . import compact_cash_ranking_v2 as P,incumbent_cash_ranking as R
from . import evening_action_model as M,evening_action_features as F
from . import convex_cash_optimizer as O

KIND='endgame-aware-incumbent-discard-potential-ranking-v1'
PUBLIC_NAMES=P.PUBLIC_NAMES+[
    'context_remaining_div55*shape_min_shanten_div6',
    'context_own_draw_horizon_div55*shape_min_shanten_div6',
    'context_maximum_peer_threat*shape_min_shanten_div6',
    'shape_mean_wait_future_local_capacity',
    'shape_mean_sequence_companion_support','shape_mean_wait_peer_lack_fraction',
]
PROJECTION=['candidate_minus_baseline_'+name for name in PUBLIC_NAMES]
INDICES=[M.FEATURE_NAMES.index(name) for name in PROJECTION]
SCORE=R.SCORE
POLICY=R.POLICY
ANCHOR=R.ANCHOR
reference=R.reference
selected_index=R.selected_index


def validate_rows(rows,digest):
    values=R.validate_rows(rows,digest)
    if any(r['kind']!='discard_ev' or any(a['type']!='discard' for a in r['legal_actions']) for r in rows):
        raise ValueError('Only complete ordinary-discard roots without a kong offer are trained')
    return values


def fit(rows,*,reference_json,reference_sha256,l2=30.):
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:raise ValueError('Positive finite l2 required')
    reference(reference_json,reference_sha256);validate_rows(rows,reference_sha256)
    x,p,n,w,keys=R.pair_arrays(rows,reference_sha256)
    compact,optimizer=O.solve(x[:,INDICES],p,n,w,l2)
    weights=np.zeros(len(M.FEATURE_NAMES));weights[INDICES]=compact
    model=dict(kind=KIND,label_semantics=M.LABEL,feature_version=F.FEATURE_VERSION,
        room_rules_sha256=F.RULES_SHA256,scoring_version=F.SCORING_VERSION,
        public_feature_names=list(F.FEATURE_NAMES),feature_names=list(M.FEATURE_NAMES),
        heads=list(R.HEADS),score_semantics=SCORE,weights=weights.tolist(),l2=l2,
        projection=list(PROJECTION),function_class='shared_linear_successor_potential_no_override_bias',
        training_scope='ordinary_discards_no_kong',rows=len(rows),roots=len(set(keys)),hands=len({r['hand_id'] for r in rows}),
        worlds_per_root=3,baseline_score=0.,baseline_anchor=ANCHOR,continuation_policy=POLICY,baseline_for_labels=POLICY,
        reference_model_json=reference_json,reference_model_sha256=reference_sha256,
        pairs=len(keys),zero_cost_pairs=int(np.sum(p+n==0)),
        weighting='equal_hands_equal_roots_equal_all_unordered_pairs',
        world_sampling='three_matched_slots_with_possible_repeats',
        decision_rule='positive potential difference; retain incumbent on ties and all kong menus',
        optimizer=optimizer,production_enabled=False,real_room_profit_proven=False)
    validate(model);return model


def validate(model):
    if (not isinstance(model,dict) or model.get('kind')!=KIND or model.get('projection')!=PROJECTION
            or model.get('function_class')!='shared_linear_successor_potential_no_override_bias'
            or model.get('training_scope')!='ordinary_discards_no_kong'):
        raise ValueError('Compatible endgame-aware ordinary-discard potential required')
    incumbent,weights=R.validate(dict(model,kind=R.KIND))
    if any(weights[i]!=0 for i in set(range(len(weights)))-set(INDICES)):
        raise ValueError('Unprojected endgame weights must be exactly zero')
    return incumbent,weights


def predict_pool(model,vectors,*,baseline_index):
    _,weights=validate(model);scores=M._residual_vectors(vectors,baseline_index)@weights;scores[baseline_index]=0.
    if not np.isfinite(scores).all():raise ValueError('Finite endgame ranking scores required')
    return scores.tolist()


class IncumbentImprovementPolicy(R.IncumbentImprovementPolicy):
    def __init__(self,native,model,*,hero,features=None,record=False):
        validate(model)
        super().__init__(native,dict(model,kind=R.KIND),hero=hero,features=features,record=record)

    def __call__(self,public,legal):
        if any(a['type']=='gang' for a in legal):return self._incumbent(public,legal)
        return super().__call__(public,legal)

"""A small shared public successor-value ranking; research only.

The same potential ranks all legal actions. No tile-coordinate coefficients,
nonbaseline preference or baseline-context offset can create an override.
"""
import math

import numpy as np

from . import incumbent_cash_ranking as R,evening_action_model as M
from . import evening_action_features as F
from . import convex_cash_optimizer as O

KIND='compact-incumbent-successor-potential-cash-ranking-v1'
PUBLIC_NAMES=[
    'shape_mean_shanten_div6','shape_mean_improving_copies_div108',
    'shape_mean_live_copies_div108','shape_mean_uniform_four_draw_income_div96',
    'shape_mean_uniform_four_draw_hit','shape_mean_mean_pattern_div32',
    'shape_mean_closed','shape_mean_pairs_div7','shape_mean_flush_shape_fraction',
    'shape_mean_triplet_types_div4','conditional_kong_units_div6','proposed_tile_raw_risk',
    'route_flush_distance_div14','route_seven_pairs_distance_div14',
    'route_flush_feasible','route_seven_pairs_feasible',
    'shape_mean_middle_material_fraction','shape_mean_jiang_material_fraction',
    'shape_mean_straight_coverage_div9',
    'context_remaining_div55*shape_mean_improving_copies_div108',
    'context_maximum_peer_threat*shape_mean_uniform_four_draw_income_div96',
    'context_active_opponents_div3*conditional_kong_units_div6',
    'route_flush_distance_div14*context_remaining_div55',
    'route_seven_pairs_distance_div14*context_remaining_div55',
]
PROJECTION=['candidate_minus_baseline_'+name for name in PUBLIC_NAMES]
INDICES=[M.FEATURE_NAMES.index(name) for name in PROJECTION]
SCORE=R.SCORE
POLICY=R.POLICY
ANCHOR=R.ANCHOR
reference=R.reference
validate_rows=R.validate_rows
selected_index=R.selected_index


def fit(rows,*,reference_json,reference_sha256,l2=30.):
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:
        raise ValueError('Positive finite compact ranking regularization required')
    reference(reference_json,reference_sha256)
    x,p,n,w,keys=R.pair_arrays(rows,reference_sha256)
    compact,optimizer=O.solve(x[:,INDICES],p,n,w,l2)
    coefficients=np.zeros(len(M.FEATURE_NAMES));coefficients[INDICES]=compact
    model=dict(kind=KIND,label_semantics=M.LABEL,feature_version=F.FEATURE_VERSION,
        room_rules_sha256=F.RULES_SHA256,scoring_version=F.SCORING_VERSION,
        public_feature_names=list(F.FEATURE_NAMES),feature_names=list(M.FEATURE_NAMES),
        heads=list(R.HEADS),score_semantics=SCORE,weights=coefficients.tolist(),l2=l2,
        rows=len(rows),roots=len(set(keys)),hands=len({r['hand_id'] for r in rows}),
        worlds_per_root=3,baseline_score=0.,baseline_anchor=ANCHOR,
        continuation_policy=POLICY,baseline_for_labels=POLICY,
        reference_model_json=reference_json,reference_model_sha256=reference_sha256,
        pairs=len(keys),zero_cost_pairs=int(np.sum(p+n==0)),
        weighting='equal_hands_equal_roots_equal_all_unordered_pairs',
        world_sampling='three_matched_slots_with_possible_repeats',
        decision_rule='strictly positive shared-potential difference; ties retain incumbent',
        projection=list(PROJECTION),function_class='shared_linear_successor_potential_no_override_bias',
        optimizer=optimizer,production_enabled=False,real_room_profit_proven=False)
    validate(model)
    return model


def validate(model):
    if (not isinstance(model,dict) or model.get('kind')!=KIND or model.get('projection')!=PROJECTION
            or model.get('function_class')!='shared_linear_successor_potential_no_override_bias'):
        raise ValueError('Compact shared successor-potential ranking model required')
    incumbent,weights=R.validate(dict(model,kind=R.KIND))
    excluded=set(range(len(weights)))-set(INDICES)
    if any(weights[i]!=0 for i in excluded):raise ValueError('Unprojected compact weights must be exactly zero')
    return incumbent,weights


def predict_pool(model,vectors,*,baseline_index):
    _,weights=validate(model)
    scores=M._residual_vectors(vectors,baseline_index)@weights;scores[baseline_index]=0.
    if not np.isfinite(scores).all():raise ValueError('Finite successor-potential scores required')
    return scores.tolist()


class IncumbentImprovementPolicy(R.IncumbentImprovementPolicy):
    def __init__(self,native,model,*,hero,features=None,record=False):
        validate(model)
        super().__init__(native,dict(model,kind=R.KIND),hero=hero,features=features,record=record)

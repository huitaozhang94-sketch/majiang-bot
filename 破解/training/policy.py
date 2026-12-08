"""Public-only discard ranker. REINFORCE learns only among minimum-shanten discards.

Opening chooses weak suit/isolated exchange tiles; reactions accept all wins and
otherwise pass. Frozen baseline ranks progress, remaining local useful tiles,
shape, then public discard safety. Local useful tiles are a shape proxy, not
exact ukeire. No concealed opponents or future wall fields are consulted.
"""
import hashlib
import json
import math
import random
from functools import lru_cache
from pathlib import Path
from engine.mj_engine import xiangting, meld_k_from_count

FEATURE_VERSION = 'public-discard-v2'
FEATURES = ['negative_shanten', 'local_live_shape', 'pairs', 'connected', 'public_safety', 'terminal_discard', 'late_public_safety']
INITIAL_WEIGHTS = [10., 2., .3, .5, .15, .05, .3]

def has_decision_profile(model):
    return any(model.get(k) for k in ('decision_profile','opening_profile','call_profile'))


def model_fingerprint(model):
    body = {k:v for k,v in model.items() if k != 'fingerprint'}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def new_model(rules_fingerprint):
    model = dict(schema_version=1, feature_version=FEATURE_VERSION, features=list(FEATURES),
        weights=list(INITIAL_WEIGHTS), rules_fingerprint=rules_fingerprint,
        training={'algorithm':'episodic_REINFORCE', 'episodes':0, 'train_seeds':[],
                  'reward':'terminal_net_score / 32', 'action_scope':'minimum_shanten_discard_ties',
                  'baseline':'frozen_public_shape_v1', 'opening_reactions':'deterministic_pass_except_hu'})
    model['fingerprint'] = model_fingerprint(model)
    return model


def new_residual_model(rules_fingerprint):
    model=new_model(rules_fingerprint)
    model.update(policy_kind='rule_residual_v1',weights=[0.]*len(FEATURES))
    model['training'].update(action_scope='final_rule_candidates_with_route_protection',
        baseline='live_rules',opening_reactions='live_rules')
    model['fingerprint']=model_fingerprint(model)
    return model


def validate_model(model, expected_rule_fingerprint=None):
    def check_finite(value):
        if isinstance(value,float) and not math.isfinite(value):raise ValueError('nonfinite model metadata')
        if isinstance(value,dict):
            for item in value.values():check_finite(item)
        elif isinstance(value,list):
            for item in value:check_finite(item)
    check_finite(model)
    if not isinstance(model, dict) or model.get('schema_version') != 1:
        raise ValueError('unsupported policy schema')
    if model.get('feature_version') != FEATURE_VERSION or model.get('features') != FEATURES:
        raise ValueError('incompatible feature schema')
    if model.get('policy_kind') not in (None,'rule_residual_v1'):
        raise ValueError('unsupported policy kind')
    if model.get('decision_profile') not in (None,'win_safety_v1','calibrated_risk_v1'):
        raise ValueError('unsupported decision profile')
    if model.get('opening_profile') not in (None,'public_clear_search_v1','public_rollout_search_v1'):
        raise ValueError('unsupported opening profile')
    if model.get('call_profile') not in (None,'ready_speed_v1'):
        raise ValueError('unsupported call profile')
    if model.get('call_profile'):
        risk=model.get('call_max_risk',.25)
        if type(risk) not in (int,float) or not math.isfinite(risk) or not 0<=risk<=.55:
            raise ValueError('invalid post-call risk bound')
    if model.get('opening_profile'):
        samples=model.get('opening_samples',48)
        if type(samples) is not int or not 1<=samples<=256:raise ValueError('invalid opening sample budget')
    if model.get('opening_profile')=='public_rollout_search_v1':
        draws=model.get('opening_draws',8)
        if type(draws) is not int or not 1<=draws<=12:raise ValueError('invalid opening draw horizon')
    if model.get('decision_profile') in ('win_safety_v1','calibrated_risk_v1'):
        w=model.get('goal_risk_weight',.25)
        if type(w) not in (int,float) or not math.isfinite(w) or not 0<=w<=.55:
            raise ValueError('invalid goal risk weight')
    if model.get('decision_profile')=='calibrated_risk_v1':
        from training.risk_calibration import FEATURES as RISK_FEATURES
        risk=model.get('risk_classifier') or {};rw=risk.get('weights')
        if (risk.get('features')!=RISK_FEATURES or not isinstance(rw,list) or len(rw)!=len(RISK_FEATURES)
                or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100 for x in rw)):
            raise ValueError('invalid calibrated risk classifier')
    weights=model.get('weights')
    if not isinstance(weights,list) or len(weights)!=len(FEATURES) or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>10000 for x in weights):
        raise ValueError('weights must be bounded finite numbers')
    if not isinstance(model.get('training'),dict) or not isinstance(model.get('rules_fingerprint'),str) or not model['rules_fingerprint']:
        raise ValueError('missing training/rules metadata')
    metadata=model['training']
    if type(metadata.get('episodes')) is not int or metadata['episodes']<0 or not isinstance(metadata.get('train_seeds'),list) or any(type(s) is not int for s in metadata['train_seeds']):
        raise ValueError('invalid training metadata')
    if expected_rule_fingerprint is not None and model['rules_fingerprint'] != expected_rule_fingerprint:
        raise ValueError('rules fingerprint mismatch')
    if model.get('fingerprint') != model_fingerprint(model):
        raise ValueError('policy fingerprint mismatch')
    return model


def load_model(path, expected_rule_fingerprint=None):
    path=Path(path)
    if path.stat().st_size > 8_000_000: raise ValueError('policy file too large')
    return validate_model(json.loads(path.read_text(encoding='utf-8')), expected_rule_fingerprint)


def save_model(model, path):
    model['fingerprint']=model_fingerprint(model)
    validate_model(model)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(model,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    temp.replace(path)


def tile_code(tile):
    if type(tile) is int and 0<=tile<27:return tile
    if isinstance(tile,dict):
        if 'code' in tile:return tile_code(tile['code'])
        suit=tile.get('suit');rank=tile.get('rank',tile.get('value',tile.get('num')))
        if isinstance(suit,str):suit={'wan':0,'tong':1,'tiao':2}.get(suit)
        if type(suit) is int and type(rank) is int and 0<=suit<=2 and 1<=rank<=9:return suit*9+rank-1
    raise ValueError('unsupported public tile')


def _tiles(value):
    if isinstance(value,int) or isinstance(value,dict) and 'suit' in value:
        yield tile_code(value)
    elif isinstance(value,list):
        for item in value: yield from _tiles(item)
    elif isinstance(value,dict):
        for key in ('tiles','cards','tile'):
            if key in value:
                yield from _tiles(value[key]);break
        else:
            for key,items in value.items():
                if str(key) in ('0','1','2','3'):yield from _tiles(items)


@lru_cache(maxsize=100000)
def _shape(hand, melds):
    counts=[hand.count(t) for t in range(27)]
    connected=sum(counts[t]*sum(counts[u] for u in range(max(t//9*9,t-2),min(t//9*9+9,t+3)) if u!=t) for t in range(27))
    useful=tuple(t for t in range(27) if counts[t] or any(counts[u] for u in range(max(t//9*9,t-2),min(t//9*9+9,t+3)) if u!=t))
    return xiangting(list(hand),melds), sum(c>=2 for c in counts), connected, useful


def extract_features(observation, action):
    state=observation.get('state',observation)
    hand=sorted(_tiles(state.get('hand',[])))
    tile=tile_code(action['tile'])
    hand.remove(tile)
    melds=meld_k_from_count(len(hand))
    shanten,pairs,connected,useful=_shape(tuple(hand),melds)
    visible=[0]*27
    river_field='river' if isinstance(state.get('river'),list) else 'discards'
    for field in ('hand','melds',river_field):
        for t in _tiles(state.get(field,[])):
            if 0<=t<27: visible[t]+=1
    opponent_melds=state.get('opponent_melds') or {}
    seats=enumerate(opponent_melds) if isinstance(opponent_melds,list) else opponent_melds.items()
    for seat,declared in seats:
        if str(seat)==str(state.get('my_index')):continue
        for t in _tiles(declared):
            if 0<=t<27:visible[t]+=1
    live=sum(max(0,4-visible[t]) for t in useful)/108.
    discards=list(_tiles(state.get('discards',[])))
    safety=min(1.,discards.count(tile)/3.)
    remaining=float(state.get('remaining_tiles',55))
    if not math.isfinite(remaining):raise ValueError('nonfinite remaining tile count')
    late=1.-min(1.,max(0.,remaining)/55.)
    return [-shanten/8.,live,pairs/7.,min(1.,connected/60.),safety,float(tile%9 in (0,8)),safety*late]


def discard_candidates(observation, actions):
    actions=[a for a in actions if a['type']=='discard']
    vectors=[extract_features(observation,a) for a in actions]
    if not actions: return [],[]
    best=max(x[0] for x in vectors)
    indices=[i for i,x in enumerate(vectors) if x[0]==best]
    return [actions[i] for i in indices],[vectors[i] for i in indices]


def probabilities(model, vectors):
    logits=[sum(w*x for w,x in zip(model['weights'],v)) for v in vectors]
    high=max(logits); exps=[math.exp(x-high) for x in logits];total=sum(exps)
    return [x/total for x in exps]


def residual_distribution(model,observation,actions,baseline,details):
    """Learn corrections to the final public rule decision, without re-filtering.

    A zero correction preserves the rule choice, including a deliberate retreat
    in shanten. The logits are differentiable in weights; rule priors are fixed
    at each observed state. No opponents' concealed information is consulted.
    """
    if model.get('policy_kind')!='rule_residual_v1':raise ValueError('not a residual policy')
    codes=[tile_code(a['tile']) for a in actions]
    if baseline not in codes:raise ValueError('baseline missing from candidates')
    vectors=[extract_features(observation,a) for a in actions]
    scores=details.get('scores',{});risks=details.get('risks',{})
    values=[float(m.get(c,0.)) for m in (scores,risks) for c in codes]
    if any(not math.isfinite(x) for x in values):raise ValueError('nonfinite rule metric')
    logits=[]
    for code,vector in zip(codes,vectors):
        prior=0. if code==baseline else (-.01
            -4.*max(0.,float(scores.get(baseline,0))-float(scores.get(code,0)))
            -4.*max(0.,float(risks.get(code,0))-float(risks.get(baseline,0))))
        logits.append(prior+sum(w*x for w,x in zip(model['weights'],vector)))
    if any(not math.isfinite(x) for x in logits):raise ValueError('nonfinite residual logit')
    eligible=[c==baseline or not (float(scores.get(c,0))<=float(scores.get(baseline,0))+1e-9
        and float(risks.get(c,0))>float(risks.get(baseline,0))+1e-9) for c in codes]
    high=max(x for x,ok in zip(logits,eligible) if ok)
    exps=[math.exp(x-high) if ok else 0. for x,ok in zip(logits,eligible)];total=sum(exps)
    return vectors,[x/total for x in exps]


def baseline_action(observation, actions):
    for kind in ('hu','zimo'):
        for action in actions:
            if action['type']==kind:return action
    discards,vectors=discard_candidates(observation,actions)
    if discards:
        return max(zip(discards,vectors),key=lambda av:(sum(w*x for w,x in zip(INITIAL_WEIGHTS,av[1])),-tile_code(av[0]['tile'])))[0]
    state=observation.get('state',observation);hand=list(_tiles(state.get('hand',[])))
    if actions and actions[0]['type']=='dingque':
        return min(actions,key=lambda a:(sum(t//9==a['suit'] for t in hand),a['suit']))
    if actions and actions[0]['type']=='huanpai':
        def weakness(a):
            tiles=[tile_code(t) for t in a['tiles']]
            return (sum(t//9==tiles[0]//9 for t in hand),sum(sum(abs(t-u)<=2 for u in hand if t//9==u//9) for t in tiles),tuple(tiles))
        return min(actions,key=weakness)
    for a in actions:
        if a['type']=='guo':return a
    if not actions:raise ValueError('empty legal action list')
    return actions[0]


def choose_action(observation, legal_actions, model=None, rng=None, deterministic=True):
    if model is None or any(a['type'] in ('hu','zimo') for a in legal_actions):
        return baseline_action(observation,legal_actions)
    if model.get('policy_kind')=='rule_residual_v1':
        raise ValueError('residual policy requires the live rule decision context')
    actions,vectors=discard_candidates(observation,legal_actions)
    if not actions:return baseline_action(observation,legal_actions)
    probs=probabilities(model,vectors)
    i=max(range(len(actions)),key=lambda i:probs[i]) if deterministic else (rng or random.Random()).choices(range(len(actions)),weights=probs)[0]
    return actions[i]


def reinforce_update(model, trajectory, reward, learning_rate):
    """Unbiased episodic score-function gradient: R * sum_t grad log pi(a_t)."""
    if not math.isfinite(reward) or not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid update')
    gradient=[0.]*len(FEATURES)
    for vectors,chosen,probs in trajectory:
        for j in range(len(FEATURES)):
            gradient[j]+=vectors[chosen][j]-sum(p*x[j] for p,x in zip(probs,vectors))
    model['weights']=[max(-100.,min(100.,w+learning_rate*reward*g)) for w,g in zip(model['weights'],gradient)]
    model['fingerprint']=model_fingerprint(model)

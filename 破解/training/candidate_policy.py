"""Public engine-derived candidate features with finite structured priors."""
import copy
import json
import math
from pathlib import Path
import re
import numpy as np
from . import full_policy as F,constraint_policy as C,constraint_objective as O

VERSION='public-candidate-constrained-ac-v3'
NORMALIZED_VERSION='public-candidate-normalized-ac-v4'
BASE_DIM=F.ACTION_DIM
EXTRA_FEATURES=['rule_candidate','rule_score','live_outs','wait_value','relative_risk','risk_known',
    'window_attack','window_known','loss_pressure','loss_known','teacher_selected','forced_lack']
ACTION_DIM=BASE_DIM+len(EXTRA_FEATURES)
STATE_DIM=F.STATE_DIM
NEEDS_TEACHER_CONTEXT=True
fingerprint=F.fingerprint
save_model=F.save_model
gradients=C.gradients
update=C.update


def _number(value):
    return float(value) if type(value) in (int,float) and math.isfinite(value) else None


def public_analysis(analysis):
    """Discard every field except the public numeric candidate contract."""
    result={}
    if not isinstance(analysis,dict):return result
    fields=('shanten','live_outs','wait_value','relative_risk','score','window_attack','loss_pressure')
    for name in ('decision_candidates','forced_discard_candidates'):
        rows=analysis.get(name)
        if not isinstance(rows,list):continue
        result[name]=[]
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('tile'),str):continue
            result[name].append({'tile':row['tile'],**{k:v for k in fields if (v:=_number(row.get(k))) is not None}})
    return result


def _entry(observation,action):
    if action.get('type')!='discard':return {},False
    code=F.tile_code(action['tile']);label='Tile(%s,%d)' % (('wan','tong','tiao')[code//9],code%9+1)
    analysis=observation.get('teacher_analysis')
    if not isinstance(analysis,dict):return {},False
    for field,forced in (('decision_candidates',False),('forced_discard_candidates',True)):
        rows=analysis.get(field)
        if not isinstance(rows,list):continue
        matches=[r for r in rows if isinstance(r,dict) and r.get('tile')==label]
        if len(matches)>1:return {},False
        if matches:return matches[0],forced
    return {},False


def _info(observation,action):
    row,forced=_entry(observation,action)
    values={k:_number(row.get(k)) for k in ('score','live_outs','wait_value','relative_risk','window_attack','loss_pressure')}
    known=(not forced and all(values[k] is not None for k in ('score','live_outs','wait_value','relative_risk')))
    return values,forced,known


def encode_action(observation,action,is_teacher=False):
    base=F.encode_action(observation,action);v,forced,known=_info(observation,action)
    def bounded(key,scale=1):return 0. if v[key] is None else max(0.,min(1.,v[key]/scale))
    extras=[float(known),math.tanh(v['score']) if known else 0.,bounded('live_outs',108),
        math.tanh(max(0.,v['wait_value'])/16) if v['wait_value'] is not None else 0.,
        bounded('relative_risk'),float(v['relative_risk'] is not None),bounded('window_attack'),
        float(v['window_attack'] is not None),math.tanh(max(0.,v['loss_pressure'])/8) if v['loss_pressure'] is not None else 0.,
        float(v['loss_pressure'] is not None),float(is_teacher),float(forced)]
    return F._finite(np.concatenate([base,extras]),ACTION_DIM)


def new_model(rules_fingerprint,seed=1729,hidden=32,normalize_actor=False):
    model=C.new_model(rules_fingerprint,seed,hidden)
    model.update(schema=VERSION,candidate_features=list(EXTRA_FEATURES),prior_profile='public_score_risk_v1')
    model['params']['actor_action']=np.vstack([model['params']['actor_action'],np.zeros((len(EXTRA_FEATURES),hidden))])
    model['training']['evaluation_seed_floor']=1001500
    if normalize_actor:
        model.update(schema=NORMALIZED_VERSION,actor_core='rms_centered_v1')
        model['training']['evaluation_seed_floor']=1001600
    return model


def from_pretrained(base):
    if base.get('schema')!=C.VERSION:raise ValueError('expected v2 constrained pretraining model')
    O.validate(base.get('constraints'))
    source=base.get('training',{}).get('source_sha256','')
    if not re.fullmatch('[0-9a-f]{64}',str(source)):raise ValueError('missing pretraining source')
    model=new_model(base['rules_fingerprint'],hidden=base['hidden'])
    for name,value in base['params'].items():
        if name=='actor_action':model['params'][name][:BASE_DIM]=value
        elif name!='actor_out':model['params'][name]=value.copy()
    model['constraints']=copy.deepcopy(base['constraints']);model['constraints']['updates']=0
    model['exploration']=base['exploration']
    model['training'].update(train_seeds=sorted(set(base['training']['train_seeds'])),
        pretraining={'model_fingerprint':C.fingerprint(base),'source_sha256':source,
            'episodes':base['training']['episodes'],'ancestor':copy.deepcopy(base['training'].get('pretraining')),
            'actor_output_reset':True,'extra_action_rows_zero':True,'optimizer_reset':True,
            'binary_heads_preserved':True,'inherited_dual_updates':base['constraints']['updates']})
    model['training']['evaluation_seed_floor']=max(1001500,base['training']['evaluation_seed_floor'])
    return model


def load_model(path,rules_fingerprint):
    path=Path(path)
    if path.stat().st_size>32_000_000:raise ValueError('model too large')
    schema=json.loads(path.read_text(encoding='utf8')).get('schema')
    if schema not in (VERSION,NORMALIZED_VERSION):raise ValueError('invalid candidate schema')
    model=C.load_model(path,rules_fingerprint,expected_schema=schema,action_dim=ACTION_DIM)
    expected_core='rms_centered_v1' if schema==NORMALIZED_VERSION else 'plain'
    if model.get('actor_core','plain')!=expected_core:raise ValueError('invalid actor core for candidate schema')
    if (model.get('candidate_features')!=EXTRA_FEATURES or model.get('prior_profile')!='public_score_risk_v1'
            or model['training']['evaluation_seed_floor']<(1001600 if schema==NORMALIZED_VERSION else 1001500)):
        raise ValueError('invalid candidate feature contract')
    return model


def from_candidate_pretrained(base):
    if base.get('schema')!=VERSION:raise ValueError('expected v3 candidate pretraining model')
    O.validate(base.get('constraints'));source=base['training'].get('source_sha256','')
    if not re.fullmatch('[0-9a-f]{64}',str(source)):raise ValueError('missing pretraining source')
    model=new_model(base['rules_fingerprint'],hidden=base['hidden'],normalize_actor=True)
    model['params']={k:v.copy() for k,v in base['params'].items()}
    model['params']['actor_out'][:]=0
    model['constraints']=copy.deepcopy(base['constraints']);model['constraints']['updates']=0
    model['exploration']=base['exploration']
    model['training'].update(train_seeds=sorted(set(base['training']['train_seeds'])),
        evaluation_seed_floor=max(1001600,base['training']['evaluation_seed_floor']),
        pretraining={'model_fingerprint':fingerprint(base),'source_sha256':source,'episodes':base['training']['episodes'],
            'ancestor':copy.deepcopy(base['training'].get('pretraining')),'actor_output_reset':True,
            'optimizer_reset':True,'binary_heads_preserved':True,'inherited_dual_updates':base['constraints']['updates'],
            'new_actor_core':'rms_centered_v1'})
    return model


def fixed_prior(model,observation,actions,vectors,teacher):
    n=len(actions);prior=np.zeros(n)
    if n<=1:return prior
    default=math.log((n-1)*(1-model['exploration'])/model['exploration']);prior[:]=-default
    tv,tf,tk=_info(observation,actions[teacher]);teacher_xt=-8*vectors[teacher,BASE_DIM-4]
    for i,action in enumerate(actions):
        if i==teacher or action.get('type')!='discard' or actions[teacher].get('type')!='discard':continue
        v,forced,known=_info(observation,action)
        worse=max(0.,-8*vectors[i,BASE_DIM-4]-teacher_xt)
        prior[i]=-max(default,4.+4*worse)
        if known and tk:
            gap=.15+6*max(0.,tv['score']-v['score'])+4*max(0.,v['relative_risk']-tv['relative_risk'])+4*worse
            prior[i]=-max(.15,gap)
        elif tf and forced and v['relative_risk'] is not None and tv['relative_risk'] is not None:
            prior[i]=-(.15+4*max(0.,v['relative_risk']-tv['relative_risk'])+4*worse)
    prior[teacher]=0.
    # A finite floor preserves positive sampling support for every non-win legal action.
    return np.clip(prior,-60.,0.)


def distribution(model,observation,actions,teacher_index):
    O.validate(model['constraints'])
    if not actions or not 0<=teacher_index<len(actions):raise ValueError('invalid legal choices')
    x=F.encode_state(observation);a=np.stack([encode_action(observation,v,i==teacher_index) for i,v in enumerate(actions)])
    wins=np.array([v['type'] in ('hu','zimo') for v in actions]);allowed=wins if wins.any() else np.ones(len(actions),dtype=bool)
    prior=fixed_prior(model,observation,actions,a,teacher_index)
    probs,values,_,_=F._forward(model,x,a,teacher_index,allowed,prior)
    if not np.isfinite(probs).all() or not np.isfinite(values).all():raise ValueError('invalid candidate estimates')
    return probs,values,{'state':x,'actions':a,'teacher':teacher_index,'allowed':allowed,'prior':prior,
        'probs':probs.copy(),'value':values.copy(),
        'policy_diagnostics':{'public_candidate':int(a[:,BASE_DIM].any()),
            'public_risk':int(a[:,BASE_DIM+EXTRA_FEATURES.index('risk_known')].any())},
        'constraint_weights':(model['constraints']['hu_weight'],model['constraints']['dealin_weight'])}


def choose(model,observation,actions,teacher_index,rng,training=False):
    probs,_,record=distribution(model,observation,actions,teacher_index)
    index=rng.choices(range(len(actions)),weights=probs)[0] if training else int(probs.argmax())
    record['chosen']=index
    if actions[index]['type']=='discard' and actions[teacher_index]['type']=='discard':
        record['policy_diagnostics']['worse_shanten']=int(record['actions'][index,BASE_DIM-4]<record['actions'][teacher_index,BASE_DIM-4]-1e-9)
    return index,record

"""Public v4 actor with frozen-reference clipped multi-epoch updates."""
import copy
import math
import re
import numpy as np
from . import full_policy as F,candidate_policy as D,constraint_policy as C,constraint_objective as O

VERSION='public-candidate-proximal-ac-v5'
NEEDS_TEACHER_CONTEXT=True
ACTION_DIM=D.ACTION_DIM
STATE_DIM=D.STATE_DIM
public_analysis=D.public_analysis
distribution=D.distribution
choose=D.choose
fingerprint=F.fingerprint
save_model=F.save_model


def _config(model,*,expected_schema=VERSION):
    config=model.get('proximal')
    if (model.get('schema')!=expected_schema or model.get('actor_core')!='rms_centered_v1'
            or model.get('candidate_features')!=D.EXTRA_FEATURES or model.get('prior_profile')!='public_score_risk_v1'
            or not isinstance(config,dict) or set(config)!= {'epochs','clip_range','target_kl'}
            or type(config['epochs']) is not int or not 1<=config['epochs']<=64):
        raise ValueError('invalid proximal schema or config')
    for key,low,high in (('clip_range',.001,1),('target_kl',1e-9,1)):
        value=config[key]
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError('invalid proximal config')
    O.validate(model.get('constraints'))
    return config


def new_model(rules_fingerprint,seed=1729,hidden=32):
    model=D.new_model(rules_fingerprint,seed,hidden,normalize_actor=True)
    model.update(schema=VERSION,proximal={'epochs':8,'clip_range':.2,'target_kl':.02})
    model['training']['evaluation_seed_floor']=1001700
    return model


def from_pretrained(base):
    if base.get('schema')!=D.NORMALIZED_VERSION or base.get('actor_core')!='rms_centered_v1':
        raise ValueError('expected validated v4 pretraining model')
    source=base.get('training',{}).get('source_sha256','')
    if not re.fullmatch('[0-9a-f]{64}',str(source)):raise ValueError('missing pretraining source')
    O.validate(base.get('constraints'))
    shapes=F._shapes(base.get('hidden'),value_heads=2,action_dim=ACTION_DIM)
    if (set(base.get('params',{}))!=set(shapes)
            or any(v.shape!=shapes[k] or not np.isfinite(v).all() for k,v in base['params'].items())):
        raise ValueError('invalid pretraining parameters')
    model=new_model(base['rules_fingerprint'],hidden=base['hidden'])
    model['params']={k:v.copy() for k,v in base['params'].items()}
    model['constraints']=copy.deepcopy(base['constraints']);model['constraints']['updates']=0
    model['exploration']=base['exploration']
    model['training'].update(train_seeds=sorted(set(base['training']['train_seeds'])),
        evaluation_seed_floor=max(1001700,base['training']['evaluation_seed_floor']),
        pretraining={'model_fingerprint':fingerprint(base),'source_sha256':source,'episodes':base['training']['episodes'],
            'ancestor':copy.deepcopy(base['training'].get('pretraining')),'all_parameters_preserved':True,
            'optimizer_reset':True,'inherited_dual_updates':base['constraints']['updates'],
            'objective':'clipped_multi_epoch_dual_constrained_actor_critic'})
    return model


def load_model(path,rules_fingerprint):
    model=C.load_model(path,rules_fingerprint,expected_schema=VERSION,action_dim=ACTION_DIM)
    _config(model)
    if model['training']['evaluation_seed_floor']<1001700:raise ValueError('invalid proximal exposure floor')
    return model


def _records(model,episodes,*,expected_schema=VERSION):
    _config(model,expected_schema=expected_schema)
    if not episodes:raise ValueError('empty proximal batch')
    weights=(model['constraints']['hu_weight'],model['constraints']['dealin_weight'])
    result=[]
    for trajectory,hu,dealin in episodes:
        if not trajectory or type(hu) is not int or type(dealin) is not int or hu not in (0,1) or dealin not in (0,1):
            raise ValueError('invalid proximal episode')
        for r in trajectory:
            if r.get('constraint_weights')!=weights:raise ValueError('batch duals were not frozen')
            a=np.asarray(r['actions']);allowed=np.asarray(r['allowed']);old=np.asarray(r['probs']);value=np.asarray(r['value'])
            chosen=r.get('chosen')
            if (a.ndim!=2 or a.shape[1]!=ACTION_DIM or not np.isfinite(a).all()
                    or np.asarray(r['state']).shape!=(STATE_DIM,) or not np.isfinite(r['state']).all()
                    or allowed.shape!=(len(a),) or allowed.dtype!=bool or not allowed.any()
                    or old.shape!=(len(a),) or not np.isfinite(old).all() or (old<0).any()
                    or abs(float(old.sum())-1)>1e-10 or (old[~allowed]!=0).any()
                    or (old[allowed]<=0).any() or type(chosen) is not int or not 0<=chosen<len(a) or not allowed[chosen]
                    or value.shape!=(2,) or not np.isfinite(value).all() or (value<0).any() or (value>1).any()):
                raise ValueError('invalid old proximal record')
            advantage=O.advantage(model['constraints'],hu,dealin,*map(float,value))
            result.append((r,hu,dealin,advantage))
    return result


def loss_and_gradients(model,episodes):
    rows=_records(model,episodes);params=model['params'];g={k:np.zeros_like(v) for k,v in params.items()}
    clip=model['proximal']['clip_range'];loss=0.;kl=0.;clipped=0
    for r,hu,dealin,advantage in rows:
        x,a=r['state'],r['actions'];chosen=r['chosen']
        probs,values,h,hv=F._forward(model,x,a,r['teacher'],r['allowed'],r['prior'])
        ratio=float(probs[chosen]/r['probs'][chosen])
        if not math.isfinite(ratio) or not np.isfinite(values).all():raise ValueError('nonfinite proximal estimate')
        limited=(advantage>0 and ratio>1+clip) or (advantage<0 and ratio<1-clip)
        clipped+=int(limited)
        loss-=min(ratio*advantage,float(np.clip(ratio,1-clip,1+clip))*advantage)/len(episodes)
        dl=probs.copy();dl[chosen]-=1
        dl*=0. if limited else ratio*advantage/len(episodes)
        g['actor_out']+=h.T@dl
        dh=dl[:,None]*params['actor_out']*(1-h*h);dcontext=dh.sum(axis=0)
        raw=x@params['actor_state']+params['actor_bias'];inv=1/np.sqrt(np.mean(raw*raw)+1e-5)
        dcontext=dcontext*inv-raw*np.mean(dcontext*raw)*inv**3
        g['actor_state']+=np.outer(x,dcontext);g['actor_bias']+=dcontext
        g['actor_action']+=a.T@(dh-dh.mean(axis=0))
        target=np.asarray([hu,dealin]);z=hv@params['value_out']+params['value_intercept']
        loss+=.5*float(np.sum(np.logaddexp(0,z)-target*z))/len(rows)
        dv=.5*(values-target)/len(rows)
        g['value_out']+=np.outer(hv,dv);g['value_intercept']+=dv
        d=(1-hv*hv)*(params['value_out']@dv)
        g['value_state']+=np.outer(x,d);g['value_bias']+=d
        allowed=r['allowed'];old=r['probs'][allowed];new=probs[allowed]
        if (new<=0).any():raise ValueError('lost allowed-action probability support')
        kl+=float(np.sum(old*(np.log(old)-np.log(new))))/len(rows)
    if not math.isfinite(loss) or not math.isfinite(kl):raise ValueError('nonfinite proximal loss')
    return loss,g,{'mean_kl':max(0.,kl),'clip_fraction':clipped/len(rows),'states':len(rows)}


def update(model,episodes,learning_rate=.003):
    config=_config(model)
    if not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid learning rate')
    rows=_records(model,episodes)
    # Validate the initial sampling policy once, not after every PPO epoch.
    for r,_,_,_ in rows:
        probs,values,_,_=F._forward(model,r['state'],r['actions'],r['teacher'],r['allowed'],r['prior'])
        if (not np.allclose(probs,r['probs'],rtol=1e-9,atol=1e-12)
                or not np.allclose(values,r['value'],rtol=1e-9,atol=1e-12)):
            raise ValueError('stale records: initial policy and critics were not frozen')
    proposed=copy.deepcopy(model);norms=[];metrics=[]
    for epoch in range(config['epochs']):
        _,gradient,_=loss_and_gradients(proposed,episodes)
        norms.append(F.apply_gradients(proposed,gradient,learning_rate,optimizer='adam'))
        loss,_,diagnostic=loss_and_gradients(proposed,episodes)
        metrics.append({'epoch':epoch+1,'loss':loss,**diagnostic})
        if diagnostic['mean_kl']>config['target_kl']:break
    proposed['training']['last_optimizer_update']={'epochs':len(metrics),'planned_epochs':config['epochs'],
        'stopped_by_kl':metrics[-1]['mean_kl']>config['target_kl'],'mean_kl':metrics[-1]['mean_kl'],
        'clip_fraction':metrics[-1]['clip_fraction'],'history':metrics}
    # No partial caller update if any later epoch fails.
    model.clear();model.update(proposed)
    return max(norms)

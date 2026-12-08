"""Whole-action actor with separate binary-event critics and frozen duals."""
import math
import re
import numpy as np
from . import full_policy as F
from . import constraint_objective as C

VERSION='public-whole-action-constrained-ac-v2'
EVENT_HEADS=['whole_round_hu','whole_round_dealin']
STATE_DIM=F.STATE_DIM
ACTION_DIM=F.ACTION_DIM
fingerprint=F.fingerprint
save_model=F.save_model


def new_model(rules_fingerprint,seed=1729,hidden=32):
    model=F.new_model(rules_fingerprint,seed,hidden)
    model.update(schema=VERSION,event_heads=list(EVENT_HEADS),constraints=C.new_state())
    model['params']['value_out']=np.zeros((hidden,2));model['params']['value_intercept']=np.zeros(2)
    model['training'].update(objective='hu>=.90_and_dealin<=.25',
        algorithm='dual_constrained_episodic_actor_critic',evaluation_seed_floor=1001400)
    return model


def from_pretrained(base):
    """Explicit parameter transfer; historical episodes never become new ones."""
    if base.get('schema')!=F.VERSION:raise ValueError('incompatible pretraining schema')
    metadata=base.get('training',{});source=metadata.get('source_sha256','')
    if not isinstance(source,str) or not re.fullmatch('[0-9a-f]{64}',source):raise ValueError('missing pretraining source')
    hidden=base.get('hidden');shapes=F._shapes(hidden)
    if set(base.get('params',{}))!=set(shapes) or any(v.shape!=shapes[k] or not np.isfinite(v).all() for k,v in base['params'].items()):
        raise ValueError('invalid pretraining parameters')
    model=new_model(base['rules_fingerprint'],hidden=hidden)
    for k in ('actor_state','actor_action','actor_bias','actor_out','value_state','value_bias'):
        model['params'][k]=base['params'][k].copy()
    model['exploration']=base['exploration']
    model['training'].update(train_seeds=sorted(set(metadata['train_seeds'])),
        pretraining={'model_fingerprint':F.fingerprint(base),'source_sha256':source,
            'episodes':metadata['episodes'],'objective':metadata.get('reward'),
            'encoder_schema':F.VERSION,'optimizer_reset':True,'binary_heads_reset':True})
    return model


def load_model(path,rules_fingerprint,*,expected_schema=VERSION,action_dim=ACTION_DIM):
    model=F.load_model(path,rules_fingerprint,expected_schema=expected_schema,value_heads=2,action_dim=action_dim)
    if expected_schema==VERSION and model.get('actor_core') not in (None,'plain'):
        raise ValueError('actor core incompatible with v2 schema')
    if model.get('event_heads')!=EVENT_HEADS:raise ValueError('invalid event-head schema')
    C.validate(model.get('constraints'))
    metadata=model['training'];floor=metadata.get('evaluation_seed_floor')
    if type(floor) is not int or floor<1001400:raise ValueError('invalid exposure floor')
    pre=metadata.get('pretraining')
    if pre is not None and (not isinstance(pre,dict) or type(pre.get('episodes')) is not int or pre['episodes']<0
            or not re.fullmatch('[0-9a-f]{64}',str(pre.get('model_fingerprint','')))
            or not re.fullmatch('[0-9a-f]{64}',str(pre.get('source_sha256','')))):
        raise ValueError('invalid pretraining lineage')
    return model


def distribution(model,observation,legal_actions,teacher_index):
    C.validate(model['constraints'])
    probs,values,record=F.distribution(model,observation,legal_actions,teacher_index)
    if not isinstance(values,np.ndarray) or values.shape!=(2,) or not np.isfinite(values).all():
        raise ValueError('invalid event estimates')
    record['constraint_weights']=(model['constraints']['hu_weight'],model['constraints']['dealin_weight'])
    return probs,values,record


def choose(model,observation,actions,teacher_index,rng,training=False):
    probs,_,record=distribution(model,observation,actions,teacher_index)
    index=rng.choices(range(len(actions)),weights=probs)[0] if training else int(probs.argmax())
    record['chosen']=index
    return index,record


def gradients(model,episodes):
    C.validate(model['constraints'])
    if not episodes:raise ValueError('empty event batch')
    p=model['params'];g={k:np.zeros_like(v) for k,v in p.items()}
    steps=sum(len(t) for t,_,_ in episodes)
    weights=(model['constraints']['hu_weight'],model['constraints']['dealin_weight'])
    for trajectory,hu,dealin in episodes:
        if hu not in (0,1) or dealin not in (0,1):raise ValueError('invalid event labels')
        for r in trajectory:
            if r.get('constraint_weights')!=weights:raise ValueError('batch dual weights were not frozen')
            x,a=r['state'],r['actions'];probs,values,h,hv=F._forward(model,x,a,r['teacher'],r['allowed'],r.get('prior'))
            if (not np.allclose(probs,r['probs'],rtol=1e-9,atol=1e-12)
                    or not np.allclose(values,r['value'],rtol=1e-9,atol=1e-12)):
                raise ValueError('batch policy and event critics were not frozen')
            advantage=C.advantage(model['constraints'],hu,dealin,*map(float,r['value']))
            dl=probs.copy();dl[r['chosen']]-=1;dl*=advantage/len(episodes)
            g['actor_out']+=h.T@dl
            dh=dl[:,None]*p['actor_out']*(1-h*h)
            dcontext=dh.sum(axis=0)
            if model.get('actor_core')=='rms_centered_v1':
                raw=x@p['actor_state']+p['actor_bias'];inv=1/np.sqrt(np.mean(raw*raw)+1e-5)
                dcontext=dcontext*inv-raw*np.mean(dcontext*raw)*inv**3
                da=dh-dh.mean(axis=0)
            else:da=dh
            g['actor_state']+=np.outer(x,dcontext);g['actor_action']+=a.T@da
            g['actor_bias']+=dcontext
            # Half the sum of two binary cross-entropies, averaged over states.
            dv=.5*(values-np.asarray([hu,dealin]))/steps
            g['value_out']+=np.outer(hv,dv);g['value_intercept']+=dv
            d=(1-hv*hv)*(p['value_out']@dv)
            g['value_state']+=np.outer(x,d);g['value_bias']+=d
    return g


def update(model,episodes,learning_rate=.01):
    return F.apply_gradients(model,gradients(model,episodes),learning_rate,optimizer='adam')

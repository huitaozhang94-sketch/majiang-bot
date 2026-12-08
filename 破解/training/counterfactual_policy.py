"""Public actor learns complete-game differences from paired simulator branches."""
import copy
import math
import re
import numpy as np
from . import full_policy as F,proximal_policy as E,constraint_policy as C

VERSION='public-counterfactual-action-ac-v6'
EXECUTION_PROFILE='offline_exact_suit_v1'
NEEDS_TEACHER_CONTEXT=True
STATE_DIM=E.STATE_DIM
ACTION_DIM=E.ACTION_DIM
public_analysis=E.public_analysis
distribution=E.distribution
choose=E.choose
fingerprint=F.fingerprint
save_model=F.save_model


def _config(model):
    proximal=E._config(model,expected_schema=VERSION)
    config=model.get('counterfactual')
    if (not isinstance(config,dict) or set(config)!= {'states_per_game','proposal_uniform_mix','execution_profile'}
            or type(config['states_per_game']) is not int or not 1<=config['states_per_game']<=8
            or config['proposal_uniform_mix']!=.5 or config['execution_profile']!=EXECUTION_PROFILE):
        raise ValueError('invalid counterfactual config')
    return proximal,config


def new_model(rules_fingerprint,seed=1729,hidden=32):
    model=E.new_model(rules_fingerprint,seed,hidden)
    model.update(schema=VERSION,counterfactual={'states_per_game':2,'proposal_uniform_mix':.5,'execution_profile':EXECUTION_PROFILE})
    model['training']['evaluation_seed_floor']=1001800
    return model


def from_pretrained(base):
    E._config(base)
    source=base.get('training',{}).get('source_sha256','')
    if not re.fullmatch('[0-9a-f]{64}',str(source)):raise ValueError('missing pretraining source')
    shapes=F._shapes(base['hidden'],value_heads=2,action_dim=ACTION_DIM)
    if set(base['params'])!=set(shapes) or any(v.shape!=shapes[k] or not np.isfinite(v).all() for k,v in base['params'].items()):
        raise ValueError('invalid pretraining parameters')
    model=new_model(base['rules_fingerprint'],hidden=base['hidden'])
    model['params']={k:v.copy() for k,v in base['params'].items()}
    model['constraints']=copy.deepcopy(base['constraints']);model['constraints']['updates']=0
    model['exploration']=base['exploration']
    model['training'].update(train_seeds=sorted(set(base['training']['train_seeds'])),
        evaluation_seed_floor=max(1001800,base['training']['evaluation_seed_floor']),
        pretraining={'model_fingerprint':fingerprint(base),'source_sha256':source,'episodes':base['training']['episodes'],
            'ancestor':copy.deepcopy(base['training'].get('pretraining')),'all_parameters_preserved':True,
            'optimizer_reset':True,'inherited_dual_updates':base['constraints']['updates'],
            'objective':'paired_terminal_event_contrasts'})
    return model


def load_model(path,rules_fingerprint):
    model=C.load_model(path,rules_fingerprint,expected_schema=VERSION,action_dim=ACTION_DIM)
    _config(model)
    if model['training']['evaluation_seed_floor']<1001800:raise ValueError('invalid counterfactual exposure floor')
    return model


def proposal_probabilities(probs,allowed,teacher,uniform_mix=.5):
    probs=np.asarray(probs);allowed=np.asarray(allowed)
    if (probs.ndim!=1 or allowed.shape!=probs.shape or allowed.dtype!=bool or not np.isfinite(probs).all()
            or type(teacher) is not int or not 0<=teacher<len(probs) or not allowed[teacher]
            or (probs[~allowed]!=0).any() or (probs[allowed]<=0).any() or abs(float(probs.sum())-1)>1e-10
            or not 0<uniform_mix<=1):raise ValueError('invalid proposal distribution')
    alternatives=allowed.copy();alternatives[teacher]=False;q=np.zeros_like(probs)
    n=int(alternatives.sum())
    if n:
        # Sum the alternatives directly to avoid cancellation at p_teacher~=1.
        q[alternatives]=(1-uniform_mix)*probs[alternatives]/probs[alternatives].sum()+uniform_mix/n
    return q


def _batch_rows(model,batches):
    _,config=_config(model)
    if not batches:raise ValueError('empty counterfactual batch')
    rows=E._records(model,[(b['records'],b['hu'],b['dealin']) for b in batches],expected_schema=VERSION)
    contrasts=[]
    for b in batches:
        records=b['records'];eligible=[i for i,r in enumerate(records) if int(r['allowed'].sum())>1]
        count=b.get('eligible_states');selected=b.get('contrasts')
        if type(count) is not int or count!=len(eligible) or not isinstance(selected,list) or len(selected)!=min(config['states_per_game'],count):
            raise ValueError('invalid eligible reservoir count')
        seen=set()
        for c in selected:
            index=c.get('record_index');j=c.get('alternative');q=c.get('proposal_probability')
            if type(index) is not int or index not in eligible or index in seen:raise ValueError('invalid reservoir index')
            seen.add(index);r=records[index]
            expected=proposal_probabilities(r['probs'],r['allowed'],r['teacher'],config['proposal_uniform_mix'])
            if (type(j) is not int or not 0<=j<len(expected) or expected[j]<=0
                    or type(q) not in (int,float) or not math.isfinite(q) or not math.isclose(q,float(expected[j]),rel_tol=1e-10,abs_tol=1e-14)):
                raise ValueError('invalid proposal probability')
            teacher=c.get('teacher_outcome');other=c.get('alternative_outcome')
            if any(not isinstance(v,(list,tuple)) or len(v)!=2 or any(type(t) is not int or t not in (0,1) for t in v) for v in (teacher,other)):
                raise ValueError('invalid terminal contrast labels')
            delta=model['constraints']['hu_weight']*(other[0]-teacher[0])-model['constraints']['dealin_weight']*(other[1]-teacher[1])
            weight=count/len(selected)/len(batches)*float(r['probs'][j])/q
            contrasts.append((r,j,delta,weight))
    return rows,contrasts


def loss_and_gradients(model,batches):
    rows,contrasts=_batch_rows(model,batches);p=model['params'];g={k:np.zeros_like(v) for k,v in p.items()}
    loss=0.;kl=0.;clipped=0;clip=model['proximal']['clip_range']
    for r,hu,dealin,_ in rows:
        x=r['state'];probs,values,_,hv=F._forward(model,x,r['actions'],r['teacher'],r['allowed'],r['prior'])
        target=np.asarray([hu,dealin]);z=hv@p['value_out']+p['value_intercept']
        loss+=.5*float(np.sum(np.logaddexp(0,z)-target*z))/len(rows)
        dv=.5*(values-target)/len(rows)
        g['value_out']+=np.outer(hv,dv);g['value_intercept']+=dv
        d=(1-hv*hv)*(p['value_out']@dv);g['value_state']+=np.outer(x,d);g['value_bias']+=d
        allowed=r['allowed'];old=r['probs'][allowed];new=probs[allowed]
        if (new<=0).any() or not np.isfinite(new).all():raise ValueError('lost allowed-action probability support')
        kl+=float(np.sum(old*(np.log(old)-np.log(new))))/len(rows)
    for r,j,delta,weight in contrasts:
        x,a=r['state'],r['actions'];probs,_,h,_=F._forward(model,x,a,r['teacher'],r['allowed'],r['prior'])
        ratio=float(probs[j]/r['probs'][j])
        limited=(delta>0 and ratio>1+clip) or (delta<0 and ratio<1-clip);clipped+=int(limited)
        loss-=weight*min(ratio*delta,float(np.clip(ratio,1-clip,1+clip))*delta)
        dl=probs.copy();dl[j]-=1;dl*=0. if limited else weight*ratio*delta
        g['actor_out']+=h.T@dl;dh=dl[:,None]*p['actor_out']*(1-h*h);dcontext=dh.sum(axis=0)
        raw=x@p['actor_state']+p['actor_bias'];inv=1/np.sqrt(np.mean(raw*raw)+1e-5)
        dcontext=dcontext*inv-raw*np.mean(dcontext*raw)*inv**3
        g['actor_state']+=np.outer(x,dcontext);g['actor_bias']+=dcontext;g['actor_action']+=a.T@(dh-dh.mean(axis=0))
    if not math.isfinite(loss) or not math.isfinite(kl):raise ValueError('nonfinite counterfactual loss')
    return loss,g,{'mean_kl':max(0.,kl),'clip_fraction':clipped/max(1,len(contrasts)),
        'states':len(rows),'contrasts':len(contrasts),'nonzero_contrasts':sum(delta!=0 for _,_,delta,_ in contrasts)}


def update(model,batches,learning_rate=.003):
    config,_=_config(model)
    if not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid learning rate')
    rows,_=_batch_rows(model,batches)
    for r,_,_,_ in rows:
        probs,values,_,_=F._forward(model,r['state'],r['actions'],r['teacher'],r['allowed'],r['prior'])
        if not np.allclose(probs,r['probs'],rtol=1e-9,atol=1e-12) or not np.allclose(values,r['value'],rtol=1e-9,atol=1e-12):
            raise ValueError('stale counterfactual reference policy or critics')
    proposed=copy.deepcopy(model);norms=[];history=[]
    for epoch in range(config['epochs']):
        _,g,_=loss_and_gradients(proposed,batches)
        norms.append(F.apply_gradients(proposed,g,learning_rate,optimizer='adam'))
        loss,_,stats=loss_and_gradients(proposed,batches);history.append({'epoch':epoch+1,'loss':loss,**stats})
        if stats['mean_kl']>config['target_kl']:break
    proposed['training']['last_optimizer_update']={'epochs':len(history),'planned_epochs':config['epochs'],
        'stopped_by_kl':history[-1]['mean_kl']>config['target_kl'],'mean_kl':history[-1]['mean_kl'],
        'clip_fraction':history[-1]['clip_fraction'],'contrasts':history[-1]['contrasts'],
        'nonzero_contrasts':history[-1]['nonzero_contrasts'],'history':history}
    model.clear();model.update(proposed)
    return max(norms)

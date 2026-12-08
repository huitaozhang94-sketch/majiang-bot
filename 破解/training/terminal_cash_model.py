"""Research-only public expected future cash, with explicit winner-exit masks."""
from collections import defaultdict
import math
import numpy as np
from . import terminal_return_model as B
from .terminal_features import FEATURE_NAMES
from .terminal_targets import LABEL

KIND='public-separated-future-cash-poisson-v3'
CHANNELS=('own_ron','own_zimo','other_income','outlay')
NUMERICAL_CASH_CEILING=512.  # Numerical guard, not a claimed room payment rule.


def public_offsets(vectors):
    x=B.inputs(vectors)
    get=lambda name:x[:,FEATURE_NAMES.index(name)]
    sign=get('ron_sign_context_interaction_bias')
    if not np.isin(sign,[-1.,0.,1.]).all():raise ValueError('valid public action sign required')
    if not np.all(get('context_cap32_known')==1):raise ValueError('explicit cap32 scope required')
    accepted=sign==1
    payers=3*get('context_active_opponents_div3')
    if np.any(payers<1) or not np.allclose(payers,np.round(payers)):
        raise ValueError('positive integral active payer count required')
    offer=np.maximum(1.,32*get('context_offer_known_pattern_div32'))
    ron=np.maximum(1.,32*get('ready_mean_pattern_div32'))
    ron[accepted]=offer[accepted]
    zimo=np.maximum(1.,32*get('ready_mean_capped_selfdraw_div32')*payers)
    return x,accepted,offer,payers,{'own_ron':ron,'own_zimo':zimo,
        'other_income':np.ones(len(x)),'outlay':np.ones(len(x))}


def arrays(rows):
    _,_,_,_,weights,groups=B.arrays(rows)
    x,accepted,offer,payers,offsets=public_offsets([r['x'] for r in rows])
    targets={key:[] for key in CHANNELS}
    for i,row in enumerate(rows):
        cash=row.get('cash')
        if (not isinstance(cash,dict) or set(cash)!=set(CHANNELS)
            or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in cash.values())):
            raise ValueError('nonnegative complete cash components required')
        if abs(cash['own_ron']+cash['own_zimo']+cash['other_income']-cash['outlay']-row['y'])>1e-9:
            raise ValueError('cash components must reconcile to future net')
        if accepted[i]!=(row['action']['type']=='hu'):
            raise ValueError('public sign must match proposed action')
        if accepted[i] and (cash['own_zimo'] or cash['outlay'] or cash['own_ron']+1e-9<offer[i]):
            raise ValueError('accepted ron must preserve offer and winner exit')
        if cash['own_ron']>32 or cash['own_zimo']>32*payers[i]+1e-9:
            raise ValueError('income exceeds known cap32 payer scope')
        for key in CHANNELS:targets[key].append(cash[key])
    return x,{k:np.asarray(v,dtype=float) for k,v in targets.items()},weights,groups,accepted,offsets


def poisson(x,y,weights,exposure,l2):
    if not np.any(y):return {'zero':True,'weights':None,'converged':True,'iterations':0}
    v=np.zeros(x.shape[1]);v[0]=math.log(float(weights@y/(weights@exposure)))
    offset=np.log(exposure);regularizer=np.diag([0.]+[l2]*(len(v)-1))

    def objective(a):
        eta=x@a+offset
        if np.max(eta)>50:return float('inf'),None,None
        mu=np.exp(eta);loss=float(weights@(mu-y*eta)+.5*l2*(a[1:]@a[1:]))
        g=x.T@(weights*(mu-y))+regularizer@a
        h=x.T@((weights*mu)[:,None]*x)+regularizer
        return loss,g,h

    converged=False
    for iteration in range(1,101):
        loss,g,h=objective(v)
        if np.max(np.abs(g))<1e-7:converged=True;break
        direction=np.linalg.solve(h,g);descent=float(g@direction)
        if not np.isfinite(direction).all() or descent<0:raise ValueError('invalid cash Newton direction')
        if descent<1e-11:converged=True;break
        for j in range(40):
            scale=2.**-j;trial=v-scale*direction
            if objective(trial)[0]<=loss-1e-4*scale*descent:v=trial;break
        else:raise ValueError('cash line search failed')
    if not converged or not np.isfinite(v).all():raise ValueError('cash optimization did not converge')
    return {'zero':False,'weights':v.tolist(),'converged':True,'iterations':iteration}


def fit(rows,*,l2=10.):
    if type(l2) not in (int,float) or not math.isfinite(l2) or l2<=0:
        raise ValueError('positive regularization required')
    x,targets,weights,groups,accepted,offsets=arrays(rows);heads={}
    for key in CHANNELS:
        mask=~accepted if key in ('own_zimo','outlay') else np.ones(len(x),dtype=bool)
        if not mask.any():raise ValueError('nonaccepted continuation targets required')
        heads[key]=poisson(x[mask],targets[key][mask],weights[mask],offsets[key][mask],l2)
    return {'kind':KIND,'label_semantics':LABEL,'feature_names':FEATURE_NAMES,'heads':heads,'l2':l2,
        'rows':len(rows),'roots':len(groups),'hands':len({r['hand_id'] for r in rows}),
        'target':'expected future ron + selfdraw + other income - future outlay; no sunk cash',
        'weighting':'equal_hand_equal_root_equal_action_before_head_masks',
        'numerical_cash_ceiling':NUMERICAL_CASH_CEILING,
        'production_enabled':False,'real_room_profit_proven':False}


def predict_components(model,vectors):
    if (model.get('kind')!=KIND or model.get('label_semantics')!=LABEL
        or model.get('feature_names')!=FEATURE_NAMES or model.get('numerical_cash_ceiling')!=NUMERICAL_CASH_CEILING
        or not isinstance(model.get('heads'),dict) or set(model['heads'])!=set(CHANNELS)):
        raise ValueError('compatible future cash model required')
    x,accepted,offer,payers,offsets=public_offsets(vectors);pred={}
    for key in CHANNELS:
        head=model['heads'][key]
        if head.get('converged') is not True or type(head.get('zero')) is not bool:
            raise ValueError('converged cash head required')
        if head['zero']:
            if head.get('weights') is not None:raise ValueError('invalid zero head')
            value=np.zeros(len(x))
        else:
            w=np.asarray(head.get('weights'),dtype=float)
            if w.shape!=(len(FEATURE_NAMES),) or not np.isfinite(w).all():raise ValueError('invalid cash weights')
            value=np.exp(np.clip(x@w+np.log(offsets[key]),-30,math.log(NUMERICAL_CASH_CEILING)))
        if key=='own_ron':value=np.minimum(32,value);value[accepted]=np.maximum(offer[accepted],value[accepted])
        if key=='own_zimo':value=np.minimum(32*payers,value)
        if key in ('own_zimo','outlay'):value[accepted]=0.
        pred[key]=value
    return [{key:float(pred[key][i]) for key in CHANNELS} for i in range(len(x))]


def predict_pool(model,vectors):
    if len(vectors)<2:raise ValueError('complete action pool required')
    values=predict_components(model,vectors)
    scores=np.asarray([v['own_ron']+v['own_zimo']+v['other_income']-v['outlay'] for v in values])
    scores-=scores.mean();return scores.tolist()


def metrics(rows,model):
    _,y,_,target,weights,groups=B.arrays(rows);pred=np.empty(len(rows));by_hand=defaultdict(list)
    for (hand,root),indices in groups.items():
        scores=predict_pool(model,[rows[i]['x'] for i in indices]);pred[indices]=scores
        base=next(i for i in indices if rows[i]['baseline'])
        chosen=base if max(scores)<=scores[indices.index(base)]+1e-10 else indices[int(np.argmax(scores))]
        by_hand[hand].append((y[chosen]-y[base],int(chosen!=base),max(y[indices])-y[chosen]))
    means=np.asarray([np.mean(v,axis=0) for v in by_hand.values()])
    return {'hands':len(by_hand),'roots':len(groups),'rows':len(rows),
        'centered_mse':float(np.average((pred-target)**2,weights=weights)),
        'zero_advantage_mse':float(np.average(target**2,weights=weights)),
        'one_action_then_frozen_policy_root_delta':float(means[:,0].mean()),
        'changed_root_fraction':float(means[:,1].mean()),'oracle_root_regret':float(means[:,2].mean()),
        'scope':'root cash calibration; not complete-policy game profit or live-room probability'}

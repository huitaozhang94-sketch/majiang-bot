"""Offline observed-ron validation. Repeated discards are not independent games."""
from collections import Counter
import math
import numpy as np
from .observed_risk import model_input, LABEL


def partition(rows, *, train_hands, calibration_hands):
    if type(train_hands) is not int or type(calibration_hands) is not int or min(train_hands,calibration_hands)<1:
        raise ValueError('positive whole-hand split sizes required')
    hands=sorted({r['hand_id'] for r in rows})
    if len(hands)<=train_hands+calibration_hands:raise ValueError('nonempty heldout test required')
    names={h:('train' if i<train_hands else 'calibration' if i<train_hands+calibration_hands else 'test') for i,h in enumerate(hands)}
    return {name:[r for r in rows if names[r['hand_id']]==name] for name in ('train','calibration','test')}


def release_gate(*,train_positives,test_hands,test_positives,candidate,baseline,brier_delta_ci):
    reasons=[]
    if train_positives<30:reasons.append('insufficient_training_positives')
    if test_hands<30:reasons.append('insufficient_real_hands')
    if test_positives<10:reasons.append('insufficient_test_positives')
    if not candidate['brier']<baseline['brier']:reasons.append('no_brier_improvement')
    if not candidate['log_loss']<baseline['log_loss']:reasons.append('no_log_loss_improvement')
    if (len(brier_delta_ci)!=2 or not all(math.isfinite(v) for v in brier_delta_ci)
            or brier_delta_ci[0]>brier_delta_ci[1] or brier_delta_ci[1]>=0):reasons.append('no_grouped_confidence')
    return {'passed':not reasons,'reasons':reasons,'minimums':{'train_positives':30,'test_hands':30,'test_positives':10}}


def _arrays(rows):
    if not rows:raise ValueError('empty outcome cohort')
    if any(r.get('y') not in (0,1) or type(r.get('hard_zero')) is not bool for r in rows):raise ValueError('binary observed labels and explicit physical mask required')
    if any(r['hard_zero'] and r['y'] for r in rows):raise ValueError('observed ron contradicts physical zero')
    if any(r.get('label_semantics',LABEL)!=LABEL for r in rows):raise ValueError('incompatible outcome semantics')
    sizes=Counter(r['hand_id'] for r in rows);n=len(rows);g=len(sizes)
    weights=np.array([n/(g*sizes[r['hand_id']]) for r in rows])
    x=np.array([model_input(r) for r in rows]);y=np.array([r['y'] for r in rows],dtype=float)
    if not np.equal(x[:,0],1).all():raise ValueError('bias feature must be one')
    return x,y,weights,np.array([r['hard_zero'] for r in rows])


def fit(rows, *, l2=1.):
    """Fixed L2 IRLS; weights are computed BEFORE removing physical-zero rows."""
    x,y,weights,zero=_arrays(rows)
    if not math.isfinite(l2) or l2<=0:raise ValueError('positive regularization required')
    eligible=~zero;x=x[eligible];y=y[eligible];weights=weights[eligible]
    if len(x)<2:raise ValueError('insufficient eligible observations')
    mass=weights.sum();yes=weights@y
    w=np.zeros(x.shape[1]);w[0]=math.log((yes+1)/(mass-yes+1))
    def objective(v):
        z=x@v;p=1/(1+np.exp(-np.clip(z,-700,700)))
        pb=1/(1+math.exp(-float(np.clip(v[0],-700,700))))
        loss=float(np.sum(weights*(np.logaddexp(0,z)-y*z))+.5*l2*(v[1:]@v[1:])+np.logaddexp(0,v[0])+np.logaddexp(0,-v[0]))
        grad=x.T@(weights*(p-y));grad[1:]+=l2*v[1:];grad[0]+=2*pb-1
        h=x.T@((weights*p*(1-p))[:,None]*x)+np.diag([0.]+[l2]*(len(v)-1));h[0,0]+=2*pb*(1-pb)
        return loss,grad,h
    converged=False
    for iteration in range(1,51):
        loss,g,h=objective(w)
        if np.max(np.abs(g))<1e-8:converged=True;break
        d=np.linalg.solve(h,g);descent=float(g@d)
        if not np.isfinite(d).all() or descent<0:raise ValueError('invalid Newton direction')
        if descent<1e-12:converged=True;break
        for j in range(40):
            scale=2.**-j;trial=w-scale*d
            if objective(trial)[0]<=loss-1e-4*scale*descent:w=trial;break
        else:raise ValueError('line search failed')
    return {'kind':'real-observed-ron-l2-logistic-v1','label':LABEL,'weights':w.tolist(),
            'l2':l2,'iterations':iteration,'converged':converged,'rows':len(rows),
            'eligible_rows':len(x),'groups':len({r['hand_id'] for r in rows}),
            'constant_probability':float((yes+1)/(mass+2)),
            'whole_hand_weights_before_physical_mask':True,'production_enabled':False}


def predict(model,rows,constant=False):
    x,_,_,zero=_arrays(rows);w=np.asarray(model['weights'])
    if w.shape!=(x.shape[1],) or not np.isfinite(w).all():raise ValueError('invalid weights')
    p=np.full(len(rows),model['constant_probability']) if constant else 1/(1+np.exp(-np.clip(x@w,-700,700)))
    p[zero]=0
    return p.tolist()


def metrics(rows,probs):
    _,y,w,_=_arrays(rows);p=np.asarray(probs,dtype=float)
    if p.shape!=y.shape or not np.isfinite(p).all() or np.any((p<0)|(p>1)):raise ValueError('invalid predictions')
    clipped=np.clip(p,1e-9,1-1e-9)
    return {'brier':float(np.average((p-y)**2,weights=w)),
            'log_loss':float(np.average(-y*np.log(clipped)-(1-y)*np.log(1-clipped),weights=w)),
            'predicted_mean':float(np.average(p,weights=w)),'observed_rate':float(np.average(y,weights=w)),
            'hands':len({r['hand_id'] for r in rows}),'rows':len(rows),'positives':int(y.sum())}


def grouped_brier_ci(rows,candidate,baseline,*,seed=161116,repetitions=4000):
    _arrays(rows)
    if len(candidate)!=len(rows) or len(baseline)!=len(rows):raise ValueError('aligned predictions required')
    groups={h:[] for h in sorted({r['hand_id'] for r in rows})}
    for r,a,b in zip(rows,candidate,baseline):groups[r['hand_id']].append((a-r['y'])**2-(b-r['y'])**2)
    means=np.array([np.mean(v) for v in groups.values()]);rng=np.random.default_rng(seed)
    draws=means[rng.integers(0,len(means),size=(repetitions,len(means)))].mean(axis=1)
    return np.quantile(draws,[.025,.975]).tolist()

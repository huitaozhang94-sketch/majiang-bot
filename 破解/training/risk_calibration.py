"""Public-feature logistic risk calibration; simulator hands are labels only."""
import math
import random
import sys
from pathlib import Path

FEATURES=['bias','active','elapsed','visible','middle','river_same','max_melds','max_tenpai','mean_tenpai','raw_risk','surface','lack_match']

def features(state,code):
    remaining=state.get('remaining_tiles')
    if type(remaining) not in (int,float) or not math.isfinite(remaining):
        raise ValueError('unknown wall count for risk calibration')
    srv=str(Path(__file__).resolve().parents[1]/'srv')
    if srv not in sys.path:sys.path.insert(0,srv)
    import infer as I
    import defense as D
    from tile_state import visible_counts,tile_code
    own=state.get('my_index',0);ps=list(I.infer_all(state,own).values())
    raw=I.deal_in_risk(state,own,[code]).get(code,0)
    surface=D.danger_table(state,own,[code]).get(code,0)
    river_count=sum(tile_code(t)==code for ts in (state.get('discards') or {}).values() for t in ts)
    values=[1.,len(ps)/3,1-max(0,min(55,remaining))/55,
        visible_counts(state).get(code,0)/4,(4-abs(code%9-4))/4,min(1,river_count/4),
        max((p['n_melds'] for p in ps),default=0)/4,
        max((p['tenpai_prob'] for p in ps),default=0),
        sum(p['tenpai_prob'] for p in ps)/max(1,len(ps)),raw,surface,
        sum(p['dingque']==code//9 for p in ps)/max(1,len(ps))]
    if any(not math.isfinite(x) for x in values):raise ValueError('nonfinite public feature')
    return [max(0.,min(1.,x)) for x in values]

def predict(model,x):
    if len(model['weights'])!=len(x):raise ValueError('risk feature dimension mismatch')
    if any(type(w) not in (int,float) or not math.isfinite(w) for w in model['weights']):
        raise ValueError('invalid risk weights')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in x):
        raise ValueError('invalid risk features')
    z=max(-40.,min(40.,sum(w*v for w,v in zip(model['weights'],x))))
    return 1/(1+math.exp(-z))

def table(state,candidates,model):
    # Known lack suits are hard game constraints, independent of the estimate.
    srv=str(Path(__file__).resolve().parents[1]/'srv')
    if srv not in sys.path:sys.path.insert(0,srv)
    import infer as I
    ps=list(I.infer_all(state,state.get('my_index',0)).values())
    return {c:(0. if ps and all(p['dingque']==c//9 for p in ps)
               else predict(model,features(state,c))) for c in candidates}

def fit(rows,epochs=5):
    if not rows:raise ValueError('empty training data')
    prior=(sum(r['y'] for r in rows)+1)/(len(rows)+2)
    model={'weights':[math.log(prior/(1-prior))]+[0.]*(len(rows[0]['x'])-1)}
    rng=random.Random(1729);indices=list(range(len(rows)))
    for _ in range(epochs):
        rng.shuffle(indices)
        for i in indices:
            r=rows[i];error=predict(model,r['x'])-r['y']
            model['weights']=[w-.08*(error*x+(.0001*w if j else 0)) for j,(w,x) in enumerate(zip(model['weights'],r['x']))]
    return model

def split(rows,train_games):
    seeds=sorted({r['seed'] for r in rows})
    if not 0<train_games<len(seeds):raise ValueError('must hold out whole games')
    train=set(seeds[:train_games])
    return [r for r in rows if r['seed'] in train],[r for r in rows if r['seed'] not in train]

def metrics(rows,model):
    pairs=sorted((predict(model,r['x']),r['y']) for r in rows);n=len(pairs)
    if not n:raise ValueError('empty validation data')
    positives=sum(y for _,y in pairs);negatives=n-positives
    concordant=0.;seen_negative=0;i=0
    while i<n:
        j=i+1
        while j<n and pairs[j][0]==pairs[i][0]:j+=1
        pos=sum(y for _,y in pairs[i:j]);neg=j-i-pos
        concordant+=pos*(seen_negative+.5*neg);seen_negative+=neg;i=j
    return {'samples':n,'positive_rate':positives/n,'predicted_mean':sum(p for p,_ in pairs)/n,
        'brier':sum((p-y)**2 for p,y in pairs)/n,
        'log_loss':-sum(y*math.log(max(p,1e-15))+(1-y)*math.log(max(1-p,1e-15)) for p,y in pairs)/n,
        'auc':concordant/(positives*negatives) if positives and negatives else None}

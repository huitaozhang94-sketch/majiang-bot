"""Offline compact, baseline-relative action values, not calibrated odds.

Paired world labels are averaged per public root. No intercept learns a root's
common payoff. The zero baseline remains selectable; production never imports
this module. Surface/inference features are relative heuristics, not rates.
"""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np
from . import public_discard_q as Q, public_win_search as S
from .rules import ProfitRulesConfig

VERSION='experimental-compact-public-discard-advantage-v1'
BASE_FEATURES=['negative_shanten','live_ukeire','wait_value','wait_types',
    'mean_wait_fan','pairs','largest_suit','lack_left','all_simples',
    'surface_risk','inferred_risk','relative_loss_pressure']
FEATURES=BASE_FEATURES+[name+':wall' for name in BASE_FEATURES]+[name+':opponent_melds' for name in BASE_FEATURES]


def source_fingerprint():
    h=hashlib.sha256(Q.source_fingerprint().encode())
    h.update(Path(__file__).read_bytes())
    h.update(Path(S.__file__).name.encode());h.update(Path(S.__file__).read_bytes())
    # All public evaluators supplying these facts are explicitly bound.
    root=Path(__file__).resolve().parents[1]
    for path in sorted((root/'srv').glob('*.py'))+sorted((root/'engine').glob('*.py')):
        h.update(str(path.relative_to(root)).encode());h.update(path.read_bytes())
    return h.hexdigest()


def features(case,candidate_tiles,baseline,rules):
    """Return baseline-first tiles and action-minus-baseline public facts."""
    root=Path(__file__).resolve().parents[1]
    for directory in (root/'engine',root/'srv'):
        if str(directory) not in sys.path:sys.path.insert(0,str(directory))
    import mj_engine as E
    import decision_value as V
    import defense as D
    import infer as I
    import strategy_value as SV
    obs=Q.public_state(case,rules);state=S._canonical_state(obs)
    hand=[Q.C._tile(t) for t in state['hand']];mk=len(state['melds'])
    if E.is_hu(hand,mk) and V.legal_suits(hand,state):raise ValueError('complete winning structure outside discard training support')
    if not isinstance(candidate_tiles,list) or not candidate_tiles or len(set(candidate_tiles))!=len(candidate_tiles):
        raise ValueError('unique declared discard tiles required')
    if (not isinstance(baseline,dict) or baseline.get('type')!='discard'
            or type(baseline.get('tile')) is not int):raise ValueError('explicit baseline discard required')
    tiles=list(dict.fromkeys([baseline['tile']]+candidate_tiles))
    if any(type(t) is not int or t not in hand for t in tiles):raise ValueError('illegal discard candidate')
    forced={t for t in hand if t//9==state['dingque_suit']}
    if forced and any(t not in forced for t in tiles):raise ValueError('mandatory lack discard violated')
    options={o['tile']:o for o in V.discard_options(hand,mk,state)}
    own=state['my_index'];profiles=I.infer_all(state,own)
    surface=D.danger_table(state,own,tiles);raw=I.deal_in_risk(state,own,tiles)
    pressure,_=SV.loss_pressure(state,own,tiles,profiles)
    remain=state.get('remaining_tiles')
    if type(remain) is not int or not 0<=remain<=108:raise ValueError('known physical wall size required')
    wall=min(1.,remain/55)
    max_melds=max((p.get('n_melds',0) for p in profiles.values()),default=0)/4
    vectors=[]
    for t in tiles:
        o=options[t];rest=hand.copy();rest.remove(t);counts=Counter(rest)
        all_tiles=rest+[Q.C._tile(c) for m in state['melds'] for c in m['tiles']]
        n=max(1,len(all_tiles));suits=Counter(c//9 for c in all_tiles)
        outs=o['ukeire'];mean_fan=o['wait_value']/outs if o['shanten']==0 and outs else 0.
        base=np.array([-o['shanten']/8,outs/108,math.log1p(o['wait_value'])/math.log(1729),
            len(o['waits'])/27,math.log1p(mean_fan)/math.log(65),
            sum(c//2 for c in counts.values())/7,max(suits.values(),default=0)/n,
            sum(c//9==state['dingque_suit'] for c in rest)/14,
            sum(c%9 not in (0,8) for c in all_tiles)/n,
            surface.get(t,0.),raw.get(t,0.),pressure.get(t,0.)/12],dtype=float)
        vectors.append(np.concatenate([base,base*wall,base*max_melds]))
    x=np.asarray(vectors)
    if x.shape!=(len(tiles),len(FEATURES)) or not np.isfinite(x).all():raise ValueError('invalid public feature matrix')
    return tiles,x-x[0]


def training_arrays(roots):
    Q._groups(roots)
    roots=[r for r in roots if r['split']=='train' and len(r['actions'])>1]
    if not roots:raise ValueError('at least one paired multi-action train root required')
    x=[];y=[];w=[]
    for r in roots:
        n=len(r['actions']);b=r['baseline_index'];a=np.asarray(r['relative_features']);target=np.asarray(r['target'])
        if a.shape!=(n,len(FEATURES)) or target.shape!=(n,3):raise ValueError('invalid paired root')
        for i in range(n):
            if i==b:continue
            x.append(a[i]-a[b]);y.append(target[i]-target[b]);w.append(1/(len(roots)*(n-1)))
    return np.asarray(x),np.asarray(y),np.asarray(w)


def fit_arrays(x,y,weights,alpha=1.):
    x=np.asarray(x,dtype=float);y=np.asarray(y,dtype=float);weights=np.asarray(weights,dtype=float)
    if (not math.isfinite(alpha) or alpha<=0 or x.ndim!=2 or x.shape[1]!=len(FEATURES)
            or not len(x) or y.shape!=(len(x),3) or weights.shape!=(len(x),)
            or not all(np.isfinite(v).all() for v in (x,y,weights)) or (weights<=0).any()):
        raise ValueError('finite paired arrays and positive regularization required')
    weights=weights/weights.sum()
    gram=x.T@(weights[:,None]*x)+alpha*np.eye(len(FEATURES))
    coef=np.linalg.solve(gram,x.T@(weights[:,None]*y))
    return {'schema':VERSION,'features':FEATURES.copy(),'alpha':float(alpha),'weights':coef,
            'selection':'delta_net/32 + delta_hu - delta_dealin','intercept':False,
            'scope':'offline fixed-continuation paired contrasts; event differences are not probabilities'}


def predict(model,x):
    x=np.asarray(x,dtype=float);w=np.asarray(model['weights'],dtype=float)
    if (model.get('schema')!=VERSION or model.get('features')!=FEATURES or model.get('intercept') is not False
            or x.ndim!=2 or x.shape[1]!=len(FEATURES) or w.shape!=(len(FEATURES),3)
            or not np.isfinite(x).all() or not np.isfinite(w).all()):raise ValueError('invalid advantage model/features')
    return x@w


def prepare(data):
    rules=ProfitRulesConfig(**data['rules']);roots=[]
    for root in data['roots']:
        if root['split']!='train':raise ValueError('training preparation excludes validation and final test')
        r=dict(root);tiles,x=features(r['case'],r['actions'],{'type':'discard','tile':r['actions'][r['baseline_index']]},rules)
        if tiles!=r['actions']:raise ValueError('paired action order changed')
        r['relative_features']=x;roots.append(r)
    return roots


def train(data,alpha=1.):
    roots=prepare(data);x,y,w=training_arrays(roots);m=fit_arrays(x,y,w,alpha)
    m.update(rules=data['rules'],rules_fingerprint=ProfitRulesConfig(**data['rules']).fingerprint(),
        training={'label_contract':data['contract'],'manifest_sha256':data['manifest_sha256'],
            'train_hand_ids':sorted({r['hand_id'] for r in roots}),
            'train_group_ids':sorted({r['group_id'] for r in roots}),
            'public_roots':len(roots),'comparison_roots':sum(len(r['actions'])>1 for r in roots),
            'hidden_worlds':sum(r['worlds'] for r in roots),'paired_actions':len(x),
            'root_equal_weighted':True,'source_sha256':source_fingerprint(),
            'training_files':[{'path':r['path'],'sha256':r['file_sha256']} for r in roots],
            'fit_mse_three_heads':np.sum(w[:,None]*(predict(m,x)-y)**2,axis=0).tolist()},
        production_eligible=False,real_game_calibrated=False)
    return m,roots


def save_model(model,path):
    p=Path(path)
    if p.exists():raise ValueError('immutable candidate already exists')
    body={**model,'weights':np.asarray(model['weights']).tolist()}
    body['fingerprint']=Q.fingerprint(body)
    p.write_text(json.dumps(body,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')


def load_model(path):
    p=Path(path)
    if p.stat().st_size>1_000_000:raise ValueError('oversized advantage model')
    m=json.loads(p.read_text(encoding='utf8'))
    if Q.fingerprint(m)!=m.get('fingerprint'):raise ValueError('model fingerprint mismatch')
    rules=ProfitRulesConfig(**m['rules'])
    if rules.fingerprint()!=m.get('rules_fingerprint'):raise ValueError('rules fingerprint mismatch')
    if m.get('training',{}).get('source_sha256')!=source_fingerprint():raise ValueError('feature source fingerprint mismatch')
    predict(m,np.zeros((1,len(FEATURES))))
    return m

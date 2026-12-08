"""Candidate-only public discard Q for a fixed, nonrecursive continuation pi.

Every real root has equal loss weight; actions divide that root's weight.
Latent branches supply only three labels after world averaging. No identity,
world contents, seeds, future offers or historical outcomes enter features.
"""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import re

import numpy as np
from . import real_case_curriculum as C,profit_policy as P,full_policy as F
from . import public_provenance as V
from .rules import ProfitRulesConfig

VERSION='experimental-public-discard-q-rms-v1'
STATE_DIM=P.STATE_DIM
ACTION_DIM=F.ACTION_DIM+1
SCALE=32.
HEADS=['net_after_root_div32','hu_after_root','dealin_after_root']
ROOT=Path(__file__).resolve().parents[1]
fingerprint=F.fingerprint
save_model=F.save_model


def source_fingerprint():
    h=hashlib.sha256()
    for name in ('public_discard_q.py','real_case_curriculum.py','profit_policy.py','full_policy.py','candidate_policy.py','policy.py','rules.py'):
        h.update(name.encode());h.update(Path(__file__).with_name(name).read_bytes())
    return h.hexdigest()


def public_state(case,rules):
    s={k:copy.deepcopy(case['observation'][k]) for k in C.PUBLIC_FIELDS if k in case['observation']}
    own=s.get('my_index')
    if type(own) is not int or not 0<=own<4 or s.get('is_my_turn') is not True:raise ValueError('confirmed own discard phase required')
    if 'discard' not in case.get('available',[]) or any(a in case['available'] for a in ('hu','zimo')):
        raise ValueError('pre-win discard menu required')
    om=[];ok=[]
    for player in range(4):
        values=s.get('melds',[]) if player==own else C._seat(s.get('opponent_melds'),player,[])
        cards=[];kinds=[]
        for meld in values:
            if not isinstance(meld,dict):raise ValueError('public meld description required')
            kind='peng' if meld.get('type')=='peng' else meld.get('gang_kind',meld.get('kind'))
            if kind not in ('peng','ming','bu','an'):raise ValueError('public kong kind required')
            cards.append(copy.deepcopy(meld['tiles']));kinds.append(kind)
        om.append(cards);ok.append(kinds)
    lack=s.get('dingque_suit',C._seat(s.get('dingque_suits'),own,None))
    if lack not in (0,1,2) or len(s.get('hand',[]))+3*len(om[own])!=14:raise ValueError('invalid public discard hand')
    state={k:copy.deepcopy(s[k]) for k in ('hand','river','discards','dingque_suits','won_players','remaining_tiles') if k in s}
    state.update(my_index=own,dingque_suit=lack,melds=om[own],meld_kinds=ok[own],opponent_melds=om,
                 opponent_meld_kinds=ok,is_my_turn=True,stage='discard',current_tile=None,pending_source=None,
                 scores=[0]*4,has_drawn=s.get('has_drawn',s.get('drawn_tile') is not None),win_offer=None,
                 passed_win_rule=rules.passed_win,passed_win_value=C._seat(s.get('passed_win_values'),own,None))
    return {'state':state,'available':['discard']}


def features(case,action,baseline,rules):
    """Only explicit public state and declared discard/baseline are encoded."""
    obs=public_state(case,rules);s=obs['state'];hand=[C._tile(t) for t in s['hand']]
    for a in (action,baseline):
        if not isinstance(a,dict) or a.get('type')!='discard' or type(a.get('tile')) is not int or a['tile'] not in hand:
            raise ValueError('explicit public discard action required')
        forced=[t for t in hand if t//9==s['dingque_suit']]
        if forced and a['tile'] not in forced:raise ValueError('candidate violates mandatory lack discard')
    return P.encode_state(obs),np.concatenate([F.encode_action(obs,action),[float(action==baseline)]])


def _groups(roots):
    hands={};sessions={};ids=set()
    for root in roots:
        split=root['split'];hand=root['hand_id'];session=root['group_id'];cid=root['case']['case_id']
        if split not in ('train','validation'):raise ValueError('test roots are forbidden')
        if cid in ids:raise ValueError('duplicate public root')
        ids.add(cid)
        for value,seen in ((hand,hands),(session,sessions)):
            if not value or value in seen and seen[value]!=split:raise ValueError('hand/session group crosses split')
            seen[value]=split


def _public_cases(ids,metadata):
    found={}
    # Stop as soon as the selected train/F03 identities are found. Do not parse
    # F04 test observations or use settled results to assemble input features.
    for text in (C.DEFAULT_DATA/'training_observations.jsonl').open(encoding='utf8'):
        stamp=re.search(r'"time": "([^"]+)"',text)
        if stamp and stamp[1]>'2026-11-14 00:23:37':break
        cid=re.search(r'"case_id": "([^"]+)"',text)
        if not cid or cid[1] not in ids:continue
        row=json.loads(text);meta=metadata[cid[1]]
        if row['hand_id']!=meta['hand_id']:raise ValueError('public hand identity mismatch')
        row.update(group_id=meta['group_id'],split=meta['split'])
        row['observation']={k:row['observation'][k] for k in C.PUBLIC_FIELDS if k in row['observation']}
        found[cid[1]]=row
        if len(found)==len(ids):break
    if set(found)!=ids:raise ValueError('missing allowed public roots; final test is not read')
    return found


def load_dataset(manifest_path):
    manifest_path=Path(manifest_path);raw=manifest_path.read_bytes();manifest=json.loads(raw)
    plan=manifest.get('plan',{});records=manifest.get('records',[])
    if plan.get('test73_accessed') is not False or not records or not plan.get('selection'):
        raise ValueError('pre-world selection and untouched final test required')
    selection=manifest_path.with_name('selection-before-worlds.json')
    if not selection.exists() or json.loads(selection.read_text(encoding='utf8'))!=plan:raise ValueError('pre-world selection manifest mismatch')
    planned={r['case_id']:r['hand_id'] for r in plan.get('roots',[])}
    if len(planned)!=len(records) or set(planned)!={r['case_id'] for r in records}:raise ValueError('incomplete root manifest')
    packets=[];metadata={};contracts=set();catalogs={}
    for record in records:
        if record.get('split') not in ('train','validation'):raise ValueError('test roots are forbidden')
        path=Path(record['path']);path=path if path.is_absolute() else ROOT/path
        payload=path.read_bytes()
        if hashlib.sha256(payload).hexdigest()!=record['sha256']:raise ValueError('label file sha mismatch')
        packet=json.loads(payload);meta=packet.get('case_metadata',{});rules=ProfitRulesConfig(**packet['rules'])
        if (packet.get('schema')!='experimental-public-discard-comparison-v1' or packet.get('valid') is not True
                or record.get('valid') is not True or packet.get('recommendation') is not None or packet.get('rejections')
                or meta.get('case_id')!=record['case_id'] or meta.get('hand_id')!=planned[record['case_id']]
                or meta.get('split')!=record['split'] or meta.get('group_id') not in ('F01','F02','F03')
                or (meta['group_id']=='F03')!=(meta['split']=='validation')
                or packet.get('source_sha256')!=plan.get('source_sha256')):raise ValueError('invalid or unisolated comparison packet')
        contracts.add((packet['source_sha256'],rules.fingerprint(),packet['continuation_policy']))
        metadata[meta['case_id']]=meta;packets.append((packet,rules,path,record['sha256']))
    if len(contracts)!=1:raise ValueError('mixed continuation/rules/source label contracts')
    cases=_public_cases(set(planned),metadata);roots=[]
    for packet,rules,path,file_sha in packets:
        cid=packet['case_metadata']['case_id'];case=cases[cid];gate=packet.get('provenance_gate')
        if C.public_input_sha(case)!=packet.get('public_sha256'):raise ValueError('changed public root hash')
        conditioned=case
        if gate:
            catalog_path=gate.get('catalog_path')
            if catalog_path not in catalogs:catalogs[catalog_path]=V.load_catalog(catalog_path)
            conditioned,binding=V.apply_verified_clearance(case,catalogs[catalog_path])
            if binding['catalog_sha256']!=gate.get('catalog_sha256'):raise ValueError('changed provenance catalog')
        if C.public_input_sha(conditioned,include_verification=True)!=packet.get('conditioned_public_sha256'):
            raise ValueError('changed conditioned public input')
        baseline=packet['baseline_action'];declared=packet['candidate_tiles']
        if (baseline.get('type')!='discard' or not isinstance(declared,list) or not declared
                or len(set(declared))!=len(declared) or any(type(t) is not int or not 0<=t<27 for t in declared)):
            raise ValueError('invalid public candidate declaration')
        actions=list(dict.fromkeys([baseline['tile']]+declared))
        encoded=[features(case,{'type':'discard','tile':t},baseline,rules) for t in actions]
        samples=packet.get('samples',[]);worlds=[];seeds=set()
        if len(samples)<16 or packet['counts']['hidden_worlds']!=len(samples):raise ValueError('at least sixteen complete worlds required')
        for sample in samples:
            if sample['world_seed'] in seeds:raise ValueError('repeated hidden world')
            seeds.add(sample['world_seed'])
            if set(sample['actions'])!={str(t) for t in actions}:raise ValueError('candidate set changed across worlds')
            values=[];world_fingerprints=set()
            for tile in actions:
                branch=sample['actions'][str(tile)]
                net=branch.get('net_score');hu=branch.get('hu_after_root');dealin=branch.get('dealin_after_root')
                if (branch.get('terminal') is not True or type(net) not in (int,float) or not math.isfinite(net)
                        or type(hu) is not int or hu not in (0,1) or type(dealin) is not int or dealin not in (0,1)
                        or branch.get('first_action')!={'type':'discard','tile':tile}):raise ValueError('invalid complete branch labels')
                values.append([net/SCALE,hu,dealin]);world_fingerprints.add(branch.get('initial_world_fingerprint'))
            if None in world_fingerprints or len(world_fingerprints)!=1:raise ValueError('branches are not paired in one hidden world')
            worlds.append(values)
        targets=np.asarray(worlds,dtype=float)
        roots.append({'case':case,'split':case['split'],'hand_id':case['hand_id'],'group_id':case['group_id'],
            'state':encoded[0][0],'action_features':np.stack([a for _,a in encoded]),'actions':actions,'baseline_index':0,
            'target':targets.mean(axis=0),'world_targets':targets,'worlds':len(worlds),'path':str(path.resolve()),'file_sha256':file_sha})
    _groups(roots)
    return {'roots':roots,'rules':rules.to_dict(),'contract':list(next(iter(contracts))),
            'manifest_sha256':hashlib.sha256(raw).hexdigest(),'selection_precommitted':True}


def new_model(rules,hidden=16,seed=1729,lambda_hu=1.,lambda_dealin=1.):
    if not isinstance(rules,ProfitRulesConfig) or type(hidden) is not int or not 4<=hidden<=64:raise ValueError('invalid discard Q shape/rules')
    if any(not math.isfinite(v) or not 0<=v<=100 for v in (lambda_hu,lambda_dealin)):raise ValueError('invalid fixed selection weights')
    rng=np.random.default_rng(seed)
    return {'schema':VERSION,'rules':rules.to_dict(),'rules_fingerprint':rules.fingerprint(),'state_dim':STATE_DIM,
        'action_dim':ACTION_DIM,'hidden':hidden,'hidden_core':'rms_before_tanh_v1','score_scale':SCALE,'heads':HEADS.copy(),
        'selection':{'criterion':'net/32 + lambda_hu*hu - lambda_dealin*dealin','lambda_hu':float(lambda_hu),'lambda_dealin':float(lambda_dealin)},
        'targets':{'hu_rate':.8,'dealin_rate':.3},
        'params':{'W':rng.normal(0,1/math.sqrt(STATE_DIM+ACTION_DIM),(STATE_DIM+ACTION_DIM,hidden)),
                  'b':np.zeros(hidden),'V':np.zeros((hidden,3)),'c':np.zeros(3)},
        'training':{'epochs':0,'train_hand_ids':[],'train_group_ids':[]},
        'scope':'candidate-only fixed-pi public continuation Q; no recursive policy or live activation'}


def _forward(model,x,a):
    x=np.asarray(x,dtype=float);a=np.asarray(a,dtype=float)
    if x.ndim!=2 or x.shape[1]!=STATE_DIM or a.shape!=(len(x),ACTION_DIM) or not len(x) or not np.isfinite(x).all() or not np.isfinite(a).all():raise ValueError('invalid public feature matrices')
    inp=np.hstack([x,a]);p=model['params'];raw=inp@p['W']+p['b']
    h=np.tanh(raw/np.sqrt(np.mean(raw*raw,axis=1,keepdims=True)+1e-5));z=h@p['V']+p['c']
    pred=z.copy();e=np.exp(-np.abs(z[:,1:]));pred[:,1:]=np.where(z[:,1:]>=0,1/(1+e),e/(1+e))
    return pred,inp,h,z


def predict(model,x,a):return _forward(model,x,a)[0]


def loss_gradients(model,x,a,target,weights=None):
    pred,inp,h,z=_forward(model,x,a);target=np.asarray(target,dtype=float)
    w=np.ones(len(pred))/len(pred) if weights is None else np.asarray(weights,dtype=float)
    if (target.shape!=pred.shape or not np.isfinite(target).all() or ((target[:,1:]<0)|(target[:,1:]>1)).any()
            or w.shape!=(len(pred),) or not np.isfinite(w).all() or (w<=0).any()):raise ValueError('invalid root-mean labels or weights')
    w=w/w.sum();loss=float(w@(.5*(pred[:,0]-target[:,0])**2+np.sum(np.maximum(z[:,1:],0)-z[:,1:]*target[:,1:]+np.log1p(np.exp(-np.abs(z[:,1:]))),axis=1)))
    dz=(pred-target)*w[:,None];dh=(dz@model['params']['V'].T)*(1-h*h)
    raw=inp@model['params']['W']+model['params']['b'];inv=1/np.sqrt(np.mean(raw*raw,axis=1,keepdims=True)+1e-5)
    draw=dh*inv-raw*np.mean(dh*raw,axis=1,keepdims=True)*inv**3
    return loss,{'W':inp.T@draw,'b':draw.sum(axis=0),'V':h.T@dz,'c':dz.sum(axis=0)}


def training_arrays(roots):
    if not roots:raise ValueError('no training roots')
    x=[];a=[];targets=[];weights=[]
    for root in roots:
        n=len(root['actions'])
        if n<1 or root['target'].shape!=(n,3):raise ValueError('invalid root actions/labels')
        x.extend([root['state']]*n);a.extend(root['action_features']);targets.extend(root['target']);weights.extend([1/(len(roots)*n)]*n)
    return np.asarray(x),np.asarray(a),np.asarray(targets),np.asarray(weights)


def train(data,epochs=600,learning_rate=.005,hidden=16,seed=1729,lambda_hu=1.,lambda_dealin=1.,output=None):
    _groups(data['roots']);roots=[r for r in data['roots'] if r['split']=='train']
    if not roots or type(epochs) is not int or epochs<1:raise ValueError('invalid training roots/epochs')
    m=new_model(ProfitRulesConfig(**data['rules']),hidden,seed,lambda_hu,lambda_dealin)
    x,a,target,w=training_arrays(roots);losses=[];initial=copy.deepcopy(m['params'])
    for _ in range(epochs):
        loss,g=loss_gradients(m,x,a,target,w);F.apply_gradients(m,g,learning_rate,optimizer='adam');losses.append(loss)
    final=loss_gradients(m,x,a,target,w)[0];pred,_,h,_=_forward(m,x,a)
    m['training'].update(epochs=epochs,learning_rate=learning_rate,seed=seed,public_roots=len(roots),
        train_hand_ids=sorted({r['hand_id'] for r in roots}),train_group_ids=sorted({r['group_id'] for r in roots}),
        hidden_worlds=sum(r['worlds'] for r in roots),root_equal_weighted=True,actions_equal_within_root=True,
        comparison_roots=sum(len(r['actions'])>1 for r in roots),single_action_value_only_roots=sum(len(r['actions'])==1 for r in roots),
        initial_loss=losses[0],final_loss=final,feature_source_sha256=source_fingerprint(),label_contract=data['contract'],
        manifest_sha256=data['manifest_sha256'],training_files=[{'path':r['path'],'sha256':r['file_sha256']} for r in roots],
        parameter_change_norm=math.sqrt(sum(float(((v-initial[k])**2).sum()) for k,v in m['params'].items())),
        hidden_saturation_fraction=float(np.mean(np.abs(h)>.99)),predicted_net_std_raw_units=float((pred[:,0]*SCALE).std()))
    if output:save_model(m,output)
    return m


fit=train


def load_model(path):
    path=Path(path)
    if path.stat().st_size>32_000_000:raise ValueError('model too large')
    m=json.loads(path.read_text(encoding='utf8'));h=m.get('hidden');rules=ProfitRulesConfig(**m.get('rules',{}))
    if (m.get('schema')!=VERSION or type(h) is not int or not 4<=h<=64 or m.get('rules_fingerprint')!=rules.fingerprint()
            or m.get('state_dim')!=STATE_DIM or m.get('action_dim')!=ACTION_DIM or m.get('score_scale')!=SCALE
            or m.get('hidden_core')!='rms_before_tanh_v1' or m.get('heads')!=HEADS or m.get('targets')!={'hu_rate':.8,'dealin_rate':.3}):raise ValueError('incompatible public discard Q model')
    shapes={'W':(STATE_DIM+ACTION_DIM,h),'b':(h,),'V':(h,3),'c':(3,)}
    if set(m.get('params',{}))!=set(shapes):raise ValueError('invalid Q parameter names')
    m['params']={k:np.asarray(v,dtype=float) for k,v in m['params'].items()}
    if any(v.shape!=shapes[k] or not np.isfinite(v).all() for k,v in m['params'].items()):raise ValueError('invalid Q parameter tensor')
    if fingerprint(m)!=m.get('fingerprint'):raise ValueError('Q fingerprint mismatch')
    return m


def select_index(pred,lambda_hu=1.,lambda_dealin=1.,net_only=False):
    values=np.asarray(pred,dtype=float)
    if values.ndim!=2 or values.shape[1]!=3 or not len(values) or not np.isfinite(values).all():raise ValueError('invalid Q predictions')
    score=values[:,0] if net_only else values[:,0]+lambda_hu*values[:,1]-lambda_dealin*values[:,2]
    return int(score.argmax())


def predict_actions(model,case,candidate_tiles,baseline):
    if not candidate_tiles or len(set(candidate_tiles))!=len(candidate_tiles):raise ValueError('explicit unique public candidates required')
    actions=list(dict.fromkeys([baseline['tile']]+list(candidate_tiles)))
    encoded=[features(case,{'type':'discard','tile':t},baseline,ProfitRulesConfig(**model['rules'])) for t in actions]
    return actions,predict(model,np.stack([s for s,_ in encoded]),np.stack([a for _,a in encoded]))


def _cluster_interval(records,key,draws=4000):
    groups={}
    for row in records:groups.setdefault(row['hand_id'],[]).append(row[key])
    if not groups:return {'mean':None,'hand_clusters':0,'ci95':None}
    point=float(np.mean([r[key] for r in records]));names=sorted(groups)
    if len(names)<2:return {'mean':point,'hand_clusters':len(names),'ci95':None}
    rng=random.Random(1729);samples=[]
    for _ in range(draws):samples.append(float(np.mean([v for name in rng.choices(names,k=len(names)) for v in groups[name]])))
    return {'mean':point,'hand_clusters':len(names),'ci95':list(map(float,np.quantile(samples,[.025,.975]))),
            'method':'whole-hand cluster percentile bootstrap of root means; not independent worlds or live calibration'}


def evaluate(model,data):
    _groups(data['roots'])
    if data['contract']!=model['training']['label_contract']:raise ValueError('label continuation/rules/source contract changed')
    output={};selection=model['selection']
    for split in ('train','validation'):
        roots=[r for r in data['roots'] if r['split']==split]
        if split=='validation' and ({r['hand_id'] for r in roots}&set(model['training']['train_hand_ids']) or {r['group_id'] for r in roots}&set(model['training']['train_group_ids'])):
            raise ValueError('validation hand/session leaked into training')
        records=[];mse=[];brier=[];rank=[];net_rank=[]
        for root in roots:
            n=len(root['actions']);pred=predict(model,np.stack([root['state']]*n),root['action_features']);target=root['target'];base=root['baseline_index']
            chosen=select_index(pred,selection['lambda_hu'],selection['lambda_dealin']);net_only=select_index(pred,net_only=True)
            oracle=select_index(target,selection['lambda_hu'],selection['lambda_dealin']);oracle_net=select_index(target,net_only=True)
            if n>1:rank.append(chosen==oracle);net_rank.append(net_only==oracle_net)
            mse.append(float(np.mean(((pred[:,0]-target[:,0])*SCALE)**2)));brier.append(np.mean((pred[None,:,1:]-root['world_targets'][:,:,1:])**2,axis=(0,1)))
            records.append({'case_id':root['case']['case_id'],'hand_id':root['hand_id'],'group_id':root['group_id'],'worlds':root['worlds'],
                'comparison_eligible':n>1,'candidate_tiles':root['actions'],'baseline_tile':root['actions'][base],
                'candidate_only_selection':root['actions'][chosen],'net_only_diagnostic_selection':root['actions'][net_only],
                'predicted':pred.tolist(),'root_mean_labels':target.tolist(),
                'selected_label_net':float(target[chosen,0]*SCALE),'selected_label_hu':float(target[chosen,1]),'selected_label_dealin':float(target[chosen,2]),
                'baseline_label_net':float(target[base,0]*SCALE),'baseline_label_hu':float(target[base,1]),'baseline_label_dealin':float(target[base,2]),
                'net_delta':float((target[chosen,0]-target[base,0])*SCALE),
                'hu_delta':float(target[chosen,1]-target[base,1]),'dealin_delta':float(target[chosen,2]-target[base,2]),
                'net_only_net_delta':float((target[net_only,0]-target[base,0])*SCALE)})
        output[split]={'roots':len(roots),'comparison_roots':sum(len(r['actions'])>1 for r in roots),
            'single_action_value_only_roots':sum(len(r['actions'])==1 for r in roots),'historical_hands':len({r['hand_id'] for r in roots}),
            'sessions':len({r['group_id'] for r in roots}),'hidden_worlds':sum(r['worlds'] for r in roots),
            'role':'training_fit_only' if split=='train' else 'independent_F03_after_model_freeze',
            'root_mean_net_mse_raw_units':float(np.mean(mse)) if roots else None,
            'event_brier_vs_world_labels':dict(zip(('hu','dealin'),map(float,np.mean(brier,axis=0)))) if roots else {},
            'weighted_score_root_mean_ranking_accuracy':float(np.mean(rank)) if rank else None,
            'net_only_ranking_accuracy_diagnostic':float(np.mean(net_rank)) if net_rank else None,
            'selected_label_mean_metrics':{name:float(np.mean([r['selected_label_'+name] for r in records])) if records else None for name in ('net','hu','dealin')},
            'baseline_label_mean_metrics':{name:float(np.mean([r['baseline_label_'+name] for r in records])) if records else None for name in ('net','hu','dealin')},
            'primary_delta':{key:_cluster_interval(records,key) for key in ('net_delta','hu_delta','dealin_delta')},
            'net_only_net_delta_diagnostic':_cluster_interval(records,'net_only_net_delta'),
            'records':records,'worlds_are_not_independent_real_roots':True,'whole_round_targets_certified':False}
    output.update(schema=VERSION,selection=copy.deepcopy(selection),targets=copy.deepcopy(model['targets']),model_fingerprint=fingerprint(model),
                  data_manifest_sha256=data['manifest_sha256'],recommendation=None,whole_round_goals_verified=False,final_test73_touched=False,
                  scope='candidate-only public root Q diagnostics; fixed baseline after first action; no live activation or calibrated posterior')
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('train','evaluate'))
    p.add_argument('--dataset',required=True);p.add_argument('--output',required=True);p.add_argument('--report');p.add_argument('--model')
    p.add_argument('--epochs',type=int,default=600);p.add_argument('--hidden',type=int,default=16);p.add_argument('--learning-rate',type=float,default=.005)
    args=p.parse_args();data=load_dataset(args.dataset)
    if Path(args.output).exists():raise ValueError('versioned output already exists')
    if args.command=='train':
        model=train(data,epochs=args.epochs,hidden=args.hidden,learning_rate=args.learning_rate,output=args.output)
        if args.report:
            report=evaluate(model,data);Path(args.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(model['training'],ensure_ascii=False,indent=2))
    else:
        model=load_model(args.model);report=evaluate(model,data)
        Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps({k:v for k,v in report['validation'].items() if k!='records'},ensure_ascii=False,indent=2))


if __name__=='__main__':main()

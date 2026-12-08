"""Experimental semantic Q(public state, accept|continue) for fixed baseline pi.

Train on root means, never treating hidden worlds as independent public roots.
No teacher prior, no recursive Q policy, no production activation or calibrated
probability claim. The accept net head learns nonnegative income beyond the
known immediate win, including possible later flower-pig receipts.
"""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from . import real_case_curriculum as C,public_win_search as S,profit_policy as P,full_policy as F
from .environment import BloodBattleEnv
from .rules import ProfitRulesConfig
from .runner import _write_json

VERSION='experimental-semantic-public-win-q-rms-v2'
ACTIONS=['accept','continue']
STATE_DIM=P.STATE_DIM
SCALE=32.
fingerprint=F.fingerprint
save_model=F.save_model


def source_fingerprint():
    h=hashlib.sha256(S.source_fingerprint().encode());h.update(Path(__file__).read_bytes());return h.hexdigest()


def _melds(values):
    cards=[];kinds=[]
    for m in values:
        if not isinstance(m,dict):raise ValueError('public meld provenance required')
        cards.append(m.get('tiles',[]));kinds.append('peng' if m.get('type')=='peng' else m.get('gang_kind',m.get('kind')))
    return cards,kinds


def public_state(case,rules):
    c=S.public_case(case);s=c['observation'];own=s['my_index'];om=[];ok=[]
    for seat in range(4):
        values=s.get('melds',[]) if seat==own else C._seat(s.get('opponent_melds'),seat,[])
        cards,kinds=_melds(values);om.append(cards);ok.append(kinds)
    values=s.get('passed_win_values')
    state={**{k:copy.deepcopy(s[k]) for k in ('hand','river','discards','dingque_suits','won_players','remaining_tiles') if k in s},
        'melds':om[own],'meld_kinds':ok[own],'opponent_melds':om,'opponent_meld_kinds':ok,
        'my_index':own,'dingque_suit':s.get('dingque_suit',C._seat(s.get('dingque_suits'),own)),
        'is_my_turn':s.get('is_my_turn') is True,'stage':'discard' if s.get('is_my_turn') is True else 'hu_response',
        'current_tile':s.get('pending_tile'),'pending_source':s.get('pending_source',s.get('last_discard_player')),
        'scores':[0]*4,'passed_win_rule':rules.passed_win,
        'passed_win_value':C._seat(values,own) if values is not None else None}
    return {'state':state,'available':list(c['available'])}


def known_accept_income(case,rules):
    """Reuse the scoring adapter on a view containing only known own cards.

    No environment reset, unknown allocation or private opponent hand is used.
    This is a plain-context experimental current-income lower bound, not the
    full continuation value after later settlement receipts.
    """
    obs=public_state(case,rules);s=obs['state'];own=s['my_index'];zimo=s['is_my_turn']
    hands=[[] for _ in range(4)];melds=[[] for _ in range(4)];kinds=[[] for _ in range(4)]
    hands[own]=[C._tile(t) for t in s['hand']]
    melds[own]=[[C._tile(t) for t in m] for m in s['melds']];kinds[own]=s['meld_kinds']
    extra=None if zimo else C._tile(s['current_tile'])
    view=SimpleNamespace(hands=hands,melds=melds,meld_kinds=kinds,rules=rules)
    fan=BloodBattleEnv.score_hand(view,own,extra,zimo,{})['fan']
    per=rules.base_score*(min(fan*2,rules.max_multiplier) if zimo and rules.zimo_mode=='add_fan'
                        else min(fan,rules.max_multiplier)+(rules.zimo_add if zimo else 0))
    return per*(3-len(s.get('won_players',[])) if zimo else 1)


def features(case,rules):
    obs=public_state(case,rules);s=obs['state'];income=known_accept_income(case,rules)
    zimo=s['is_my_turn'];payers=3-len(s.get('won_players',[])) if zimo else 1
    obs['state']['win_offer']={'kind':'zimo' if zimo else 'hu','total_income':income,
        'payers':payers,'payment_per_payer':income/payers}
    return P.encode_state(obs)


def _group(case):
    if case.get('hand_id'):return 'hand:'+case['hand_id']
    seed=(case.get('source') or {}).get('simulation_seed')
    if type(seed) is not int or not str(case.get('case_id','')).startswith(f'simulation-{seed}-'):
        raise ValueError('explicit source simulation game seed required')
    return 'simulation:'+str(seed)


def _groups(roots):
    seen={}
    for root in roots:
        if root['split'] not in ('train','validation'):raise ValueError('only train/validation roots allowed; final holdout untouched')
        if root['group'] in seen and seen[root['group']]!=root['split']:raise ValueError('group crosses train/validation split')
        seen[root['group']]=root['split']


def load_dataset(manifest_path):
    manifest_path=Path(manifest_path);manifest=json.loads(manifest_path.read_text(encoding='utf8'))
    if manifest.get('split_before_latent_sampling') is not True or manifest.get('final_test73_touched') is not False:
        raise ValueError('dataset lacks pre-world group split')
    commit=manifest.get('precommit_plan',{});plan_path=Path(commit.get('path',''))
    if not plan_path.is_file() or hashlib.sha256(plan_path.read_bytes()).hexdigest()!=commit.get('sha256'):
        raise ValueError('missing or changed frozen root plan')
    plan=json.loads(plan_path.read_bytes());stage=manifest.get('precommit_binding_stage')
    if plan.get('schema')!='frozen-public-root-plan-v1' or plan.get('binding_stage')!=stage or stage not in ('before_world_sampling','posthoc_integrity_for_development'):
        raise ValueError('invalid pre-world plan role contract')
    planned={r['case_id']:r for r in plan.get('roots',[])}
    if len(planned)!=len(plan.get('roots',[])) or len(planned)!=len(manifest['records']):raise ValueError('duplicate or incomplete root plan')
    roots=[];contracts=set();ids=set();rules=None
    for record in manifest['records']:
        path=Path(record['path']);body=path.read_bytes()
        if hashlib.sha256(body).hexdigest()!=record.get('file_sha256'):raise ValueError('label file SHA mismatch')
        packet=json.loads(body)
        case=packet['public_root'];config=ProfitRulesConfig(**packet['rules'])
        cid=record.get('case_id');entry=planned.get(cid)
        if entry is None or cid!=case.get('case_id'):raise ValueError('record/packet/plan identity mismatch')
        for key in ('case_id','hand_id','source','split'):
            if record.get(key)!=entry.get(key) or case.get(key)!=entry.get(key):raise ValueError('record/packet/plan identity or role mismatch: '+key)
        if any(packet.get('case_metadata',{}).get(k)!=case.get(k) for k in ('case_id','hand_id','split')):
            raise ValueError('packet metadata identity/role mismatch')
        if (C.public_input_sha(case)!=entry.get('source_public_sha256')
                or C.public_input_sha(case,include_verification=True)!=entry.get('conditioned_public_sha256')):
            raise ValueError('root plan public input hash mismatch')
        n=len(packet.get('samples',[]));ws=packet.get('world_seeds');rs=packet.get('rollout_seeds')
        if (record.get('valid') is not True or record.get('worlds')!=n or entry.get('worlds')!=n
                or ws!=entry.get('world_seeds') or rs!=entry.get('rollout_seeds')
                or not isinstance(ws,list) or not isinstance(rs,list) or len(ws)!=n or len(rs)!=n
                or any(type(v) is not int for v in ws+rs) or len(set(ws))!=n or len(set(rs))!=n or set(ws)&set(rs)
                or packet.get('counts',{}).get('hidden_worlds')!=n
                or packet.get('counts',{}).get('primary_terminal_branches')!=2*n):
            raise ValueError('root plan/world sample count or seed contract mismatch')
        if (packet.get('source_sha256')!=manifest.get('source_sha256')
                or packet.get('decline_executor',{}).get('root_rule')!='fixed_public_discard_only'):
            raise ValueError('source or semantic continuation policy contract mismatch')
        if (packet.get('valid') is not True or config.fingerprint()!=packet['rules_fingerprint']
                or len(packet.get('samples',[]))<16 or packet.get('recommendation') is not None
                or C.public_input_sha(case)!=packet.get('source_public_sha256')
                or C.public_input_sha(case,include_verification=True)!=packet.get('conditioned_public_sha256')):
            raise ValueError('invalid or changed public comparison data')
        if cid in ids:raise ValueError('duplicate public root')
        ids.add(cid);contracts.add((packet['source_sha256'],packet['rules_fingerprint'],packet['continuation_policy'],packet['executor_sha256']))
        rules=config;anchor=known_accept_income(case,config)/SCALE;rows=[]
        for index,sample in enumerate(packet['samples']):
            accepted=sample.get('accept',{});declined=sample.get('decline',{})
            world_fp=accepted.get('initial_world_fingerprint')
            if (sample.get('world_seed')!=ws[index] or sample.get('rollout_seed')!=rs[index]
                    or not isinstance(world_fp,str) or len(world_fp)!=64 or any(c not in '0123456789abcdef' for c in world_fp)
                    or declined.get('initial_world_fingerprint')!=world_fp
                    or any(b.get('rollout_seed')!=rs[index] for b in (accepted,declined))):
                raise ValueError('paired world identity/fingerprint/rollout mismatch')
            kind='zimo' if case['observation'].get('is_my_turn') is True else 'hu'
            decline_kind='discard' if kind=='zimo' else 'guo'
            if (accepted.get('first_action',{}).get('type')!=kind
                    or declined.get('first_action',{}).get('type')!=decline_kind
                    or declined.get('first_action')!=packet['decline_executor'].get('action')):
                raise ValueError('paired root action semantic mismatch')
            for key in ('net_score','hu_after_root','dealin_after_root','next_win_available'):
                if sample.get('accept_minus_decline',{}).get(key)!=accepted.get(key,0)-declined.get(key,0):
                    raise ValueError('paired branch difference label mismatch')
            values=[]
            for name in ('accept','decline'):
                b=sample[name]
                if b.get('terminal') is not True or not math.isfinite(b['net_score']):raise ValueError('incomplete branch labels')
                h,d=b['hu_after_root'],b['dealin_after_root']
                if h not in (0,1) or d not in (0,1):raise ValueError('invalid after-root event labels')
                values.append([b['net_score']/SCALE,h,d])
            if values[0][0]<anchor-1e-12 or values[0][1:]!=[1,0]:raise ValueError('accept labels violate known income/event lower bounds')
            rows.append(values)
        worlds=np.asarray(rows,dtype=float)
        roots.append({'case':case,'group':_group(case),'split':case['split'],'state':features(case,config),
            'anchor':anchor,'target':worlds.mean(axis=0),'world_targets':worlds,'worlds':len(rows),
            'path':str(path.resolve()),'file_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    if not roots or len(contracts)!=1 or ids!=set(planned):raise ValueError('mixed rules/source/continuation policies or incomplete plan')
    _groups(roots)
    return {'roots':roots,'rules':rules.to_dict(),'contract':list(next(iter(contracts))),
            'precommit_binding_stage':stage,'precommit_plan_sha256':commit['sha256'],
            'manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest()}


def new_model(rules,hidden=8,seed=1729):
    if type(hidden) is not int or not 4<=hidden<=64:raise ValueError('invalid hidden size')
    rng=np.random.default_rng(seed)
    return {'schema':VERSION,'rules':rules.to_dict(),'rules_fingerprint':rules.fingerprint(),'hidden':hidden,
        'actions':ACTIONS.copy(),'state_dim':STATE_DIM,'score_scale':SCALE,'hidden_core':'rms_before_tanh_v1',
        'heads':['net_after_root_div32','hu_after_root','dealin_after_root'],
        'params':{'W':rng.normal(0,1/math.sqrt(STATE_DIM+2),(STATE_DIM+2,hidden)),
                  'b':np.zeros(hidden),'V':np.zeros((hidden,3)),'c':np.zeros(3)},
        'training':{'epochs':0,'train_groups':[]},
        'scope':'experimental fixed-baseline continuation Q; no recursive Q policy or production activation'}


def _forward(model,x,actions,anchors):
    x=np.asarray(x,dtype=float);a=np.asarray(actions);anchor=np.asarray(anchors,dtype=float)
    if x.ndim!=2 or x.shape[1]!=STATE_DIM or a.shape!=(len(x),) or anchor.shape!=(len(x),) or not np.isfinite(x).all():
        raise ValueError('invalid public Q input')
    if not np.isin(a,[0,1]).all() or not np.isfinite(anchor).all() or (anchor<0).any():raise ValueError('invalid semantic actions/income')
    inp=np.hstack([x,np.eye(2)[a]]);p=model['params'];raw=inp@p['W']+p['b']
    h=np.tanh(raw/np.sqrt(np.mean(raw*raw,axis=1,keepdims=True)+1e-5));z=h@p['V']+p['c']
    pred=z.copy();v=z[:,0]-5
    accepted=a==0
    pred[accepted,0]=anchor[accepted]+np.maximum(v[accepted],0)+np.log1p(np.exp(-np.abs(v[accepted])))
    e=np.exp(-np.abs(z[:,1:]));pred[:,1:]=np.where(z[:,1:]>=0,1/(1+e),e/(1+e))
    return pred,inp,h,z


def predict(model,x,actions,anchors):return _forward(model,x,actions,anchors)[0]


def loss_gradients(model,x,actions,anchors,target):
    pred,inp,h,z=_forward(model,x,actions,anchors);target=np.asarray(target,dtype=float);n=len(pred)
    if target.shape!=pred.shape or not np.isfinite(target).all() or ((target[:,1:]<0)|(target[:,1:]>1)).any():raise ValueError('invalid Q targets')
    # Softplus-stable binary cross entropy on fractional root-mean labels.
    loss=float(np.mean(.5*(pred[:,0]-target[:,0])**2+np.sum(np.maximum(z[:,1:],0)-z[:,1:]*target[:,1:]+np.log1p(np.exp(-np.abs(z[:,1:]))),axis=1)))
    dz=pred-target;accepted=np.asarray(actions)==0;u=z[accepted,0]-5
    e=np.exp(-np.abs(u));derivative=np.where(u>=0,1/(1+e),e/(1+e));dz[accepted,0]*=derivative;dz/=n
    dh=(dz@model['params']['V'].T)*(1-h*h)
    raw=inp@model['params']['W']+model['params']['b'];inv=1/np.sqrt(np.mean(raw*raw,axis=1,keepdims=True)+1e-5)
    draw=dh*inv-raw*np.mean(dh*raw,axis=1,keepdims=True)*inv**3
    return loss,{'V':h.T@dz,'c':dz.sum(axis=0),'W':inp.T@draw,'b':draw.sum(axis=0)}


def train(data,epochs=200,learning_rate=.01,hidden=8,seed=1729,output=None):
    _groups(data['roots']);roots=[r for r in data['roots'] if r['split']=='train']
    if not roots or type(epochs) is not int or epochs<1:raise ValueError('invalid training roots/epochs')
    model=new_model(ProfitRulesConfig(**data['rules']),hidden,seed)
    x=np.stack([r['state'] for r in roots for _ in ACTIONS]);a=np.tile([0,1],len(roots))
    anchor=np.asarray([r['anchor'] for r in roots for _ in ACTIONS]);target=np.vstack([r['target'] for r in roots]);losses=[]
    before={k:v.copy() for k,v in model['params'].items()}
    for _ in range(epochs):
        loss,g=loss_gradients(model,x,a,anchor,target);F.apply_gradients(model,g,learning_rate,optimizer='adam');losses.append(loss)
    model['training'].update(epochs=epochs,learning_rate=learning_rate,train_groups=sorted({r['group'] for r in roots}),
        public_roots=len(roots),hidden_worlds=sum(r['worlds'] for r in roots),root_equal_weighted=True,
        source_sha256=source_fingerprint(),label_contract=data['contract'],manifest_sha256=data['manifest_sha256'],
        precommit_plan_sha256=data['precommit_plan_sha256'],precommit_binding_stage=data['precommit_binding_stage'],
        training_files=[{'path':r['path'],'sha256':r['file_sha256']} for r in roots],
        initial_loss=losses[0],final_loss=losses[-1],parameter_change_norm=math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items())))
    if output:save_model(model,output)
    return model


def load_model(path):
    path=Path(path)
    if path.stat().st_size>32_000_000:raise ValueError('model too large')
    m=json.loads(path.read_text(encoding='utf8'));h=m.get('hidden');rules=ProfitRulesConfig(**m.get('rules',{}))
    if (m.get('schema')!=VERSION or type(h) is not int or not 4<=h<=64 or m.get('state_dim')!=STATE_DIM
            or m.get('rules_fingerprint')!=rules.fingerprint() or m.get('actions')!=ACTIONS or m.get('score_scale')!=SCALE
            or m.get('hidden_core')!='rms_before_tanh_v1'):raise ValueError('invalid semantic Q model')
    shapes={'W':(STATE_DIM+2,h),'b':(h,),'V':(h,3),'c':(3,)}
    if set(m.get('params',{}))!=set(shapes):raise ValueError('invalid Q parameters')
    m['params']={k:np.asarray(v,dtype=float) for k,v in m['params'].items()}
    if any(v.shape!=shapes[k] or not np.isfinite(v).all() for k,v in m['params'].items()):raise ValueError('invalid Q tensor')
    # Fingerprints serialize optimizer arrays identically as nested JSON lists.
    if fingerprint(m)!=m.get('fingerprint'):raise ValueError('Q fingerprint mismatch')
    return m


def _simple_baselines(data):
    training=[r for r in data['roots'] if r['split']=='train']
    if not training:raise ValueError('baseline fitting requires training roots')
    incomes=sorted({r['anchor']*SCALE for r in training});thresholds=[-1.]+incomes
    def delta(root,chosen):return float((root['target'][chosen,0]-root['target'][0,0])*SCALE)
    # Ties prefer accepting more, with every choice based only on train labels.
    threshold=max(thresholds,key=lambda t:(sum(delta(r,int(r['anchor']*SCALE<=t)) for r in training),-t))
    constant=float(np.mean([r['target'][1,0]*SCALE for r in training]))
    extra=float(np.mean([max(0.,(r['target'][0,0]-r['anchor'])*SCALE) for r in training]))
    result={}
    for name,chooser in (('always_accept',lambda r:0),
            ('income_threshold',lambda r:int(r['anchor']*SCALE<=threshold)),
            ('constant_continue',lambda r:int(constant>r['anchor']*SCALE+extra))):
        item={}
        for split in ('train','validation'):
            roots=[r for r in data['roots'] if r['split']==split]
            item[split]={'roots':len(roots),'mean_delta_vs_accept':float(np.mean([delta(r,chooser(r)) for r in roots])) if roots else None,
                'root_mean_ranking_accuracy':float(np.mean([chooser(r)==int(r['target'][:,0].argmax()) for r in roots])) if roots else None}
        result[name]=item
    result['income_threshold']['train_fitted_threshold']=threshold
    result['constant_continue'].update(train_fitted_continue_net=constant,train_fitted_accept_extra_net=extra)
    result['scope']='simple public-income baselines fit on train roots only; no validation tuning'
    return result


def evaluate(model,data,validation_role='development_reused'):
    _groups(data['roots'])
    if validation_role not in ('development_reused','precommitted_new_simulation_groups'):raise ValueError('invalid validation role')
    if validation_role=='precommitted_new_simulation_groups' and data.get('precommit_binding_stage')!='before_world_sampling':
        raise ValueError('fresh validation requires a before-world frozen root plan')
    if data['contract']!=model['training']['label_contract']:raise ValueError('continuation policy/source mismatch')
    result={}
    for split in ('train','validation'):
        roots=[r for r in data['roots'] if r['split']==split];records=[];mses=[];world_mses=[];briers=[];ranking=[];deltas=[]
        if split=='validation' and {r['group'] for r in roots}&set(model['training']['train_groups']):raise ValueError('validation group leaked into training')
        for r in roots:
            pred=predict(model,np.stack([r['state']]*2),np.asarray([0,1]),np.asarray([r['anchor']]*2));chosen=int(pred[:,0].argmax())
            true=r['target'];truth=int(true[:,0].argmax());ranking.append(chosen==truth)
            mses.append(float(np.mean(((pred[:,0]-true[:,0])*SCALE)**2)))
            world_mses.append(float(np.mean(((pred[None,:,0]-r['world_targets'][:,:,0])*SCALE)**2)))
            briers.append(np.mean((pred[None,:,1:]-r['world_targets'][:,:,1:])**2,axis=(0,1)))
            delta=float((true[chosen,0]-true[0,0])*SCALE);deltas.append(delta)
            records.append({'case_id':r['case']['case_id'],'group':r['group'],'worlds':r['worlds'],
                'known_accept_income':r['anchor']*SCALE,'predicted':{name:{'net_score':float(pred[i,0]*SCALE),
                    'hu_after_root':float(pred[i,1]),'dealin_after_root':float(pred[i,2])} for i,name in enumerate(ACTIONS)},
                'candidate_semantic_action_not_recommendation':ACTIONS[chosen],
                'paired_label_mean_net':[float(v*SCALE) for v in true[:,0]],'oracle_root_mean_semantic_for_ranking_only':ACTIONS[truth],
                'candidate_minus_always_accept_net':delta,'exact_training_group':r['group'] in model['training']['train_groups']})
        result[split]={'roots':len(roots),'source_groups':len({r['group'] for r in roots}),'hidden_worlds':sum(r['worlds'] for r in roots),
            'evaluation_role':('training_fit_only' if split=='train' else validation_role),
            'fresh_validation_claim':split=='validation' and validation_role=='precommitted_new_simulation_groups',
            'net_mse_vs_root_mean':float(np.mean(mses)) if roots else None,'net_mse_vs_sampled_worlds':float(np.mean(world_mses)) if roots else None,
            'raw_network_event_brier':dict(zip(('hu_after_root','dealin_after_root'),map(float,np.mean(briers,axis=0)))) if roots else {},
            'root_mean_net_ranking_accuracy':float(np.mean(ranking)) if roots else None,
            'candidate_minus_always_accept_net':S._estimate(deltas,71123) if roots else None,'records':records,
            'conditional_root_metrics_not_whole_round_verification':True}
    result.update(schema=VERSION,model_fingerprint=fingerprint(model),model_source_sha256=model['training']['source_sha256'],
        dataset_manifest_sha256=data['manifest_sha256'],training_support_groups=len(model['training']['train_groups']),
        accept_anchor='current public win income lower bound plus learned nonnegative extra final-settlement income; analytic accept event labels are validation checks',
        selection_rule='net-only root ranking diagnostic; event forecasts are not an80/30 conditional or whole-round constraint gate',
        continuation_policy='one semantic root choice then frozen baseline pi; never recursively re-enter Q',
        uncertainty='small heldout root groups and finite physical prior; network estimates are not calibrated live probabilities',
        final_test73_touched=False,recommendation=None,whole_round_goals_verified=False,
        scope='experimental public-conditioned comparison-data distillation only; no live execution or activation')
    result['simple_baselines']=_simple_baselines(data)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--dataset',required=True);p.add_argument('--output',required=True)
    p.add_argument('--report',required=True);p.add_argument('--epochs',type=int,default=200);p.add_argument('--learning-rate',type=float,default=.01)
    p.add_argument('--hidden',type=int,default=8)
    p.add_argument('--validation-role',choices=('development_reused','precommitted_new_simulation_groups'),default='development_reused')
    a=vars(p.parse_args());dataset=a.pop('dataset');report=a.pop('report');role=a.pop('validation_role')
    data=load_dataset(dataset);model=train(data,**a);result=evaluate(model,data,validation_role=role);_write_json(report,result)
    print(json.dumps({k:({x:y for x,y in v.items() if x!='records'} if k in ('train','validation') else v) for k,v in result.items()},ensure_ascii=False,indent=2))


if __name__=='__main__':main()

"""Offline whole-round actor/critic, three frozen live-rule opponents.

python -m training.full_runner train --episodes 256 --output artifacts/rl/full/candidate.json
python -m training.full_runner evaluate --model artifacts/rl/full/candidate.json --pairs 100
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time
import numpy as np
from . import full_policy as F
from .environment import BloodBattleEnv
from .rules import RulesConfig
from .runner import live_baseline_action,baseline_source_tree_sha256,summarize_pairs,_write_json


def source_fingerprint():
    digest=hashlib.sha256(baseline_source_tree_sha256('live').encode())
    for name in ('full_policy.py','full_runner.py','goal_metrics.py','policy.py'):
        digest.update(name.encode());digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()


def play_game(seed,model,candidate_seat,training=False,max_steps=2000,*,policy=None,collect_values=False):
    env=BloodBattleEnv(seed);rng=random.Random(seed*1009+candidate_seat*9176+733)
    actor=F if policy is None else policy
    trajectory=[];stats=Counter();steps=0
    while not env.terminal:
        if steps>=max_steps:raise RuntimeError('truncated complete round')
        obs=env.observe();legal=env.legal_actions()
        if env.current_player==candidate_seat and getattr(actor,'NEEDS_TEACHER_CONTEXT',False):
            teacher,response=live_baseline_action(obs,legal,with_response=True)
            obs['teacher_analysis']=actor.public_analysis(response.get('analysis'))
        else:teacher=live_baseline_action(obs,legal)
        if env.current_player==candidate_seat:
            teacher_index=legal.index(teacher)
            index,record=actor.choose(model,obs,legal,teacher_index,rng,training=training)
            action=legal[index]
            stats['compared']+=1;stats['changed']+=int(action!=teacher)
            stats['stage_'+env.stage]+=1
            if action!=teacher:stats['changed_'+action['type']]+=1
            for key,value in record.get('policy_diagnostics',{}).items():
                if not isinstance(key,str) or type(value) is not int or value<0:raise ValueError('invalid public policy diagnostic')
                stats['diagnostic_'+key]+=value
            if training or collect_values:trajectory.append(record)
        else:action=teacher
        env.step(action);steps+=1
    env.assert_invariants()
    hu=[0]*4;dealin=[0]*4;loss=[Counter() for _ in range(4)]
    for event in env.events:
        if event.get('type')=='hu':
            hu[event['winner']]+=1
            if not event.get('zimo') and event.get('from') is not None:dealin[event['from']]+=1
    for e in env.ledger:loss[e['payer']][e['reason']]+=e['amount']
    game={'seed':seed,'candidate_seat':candidate_seat,'terminal':True,'steps':steps,
        'scores':list(env.scores),'hu':hu,'dealin':dealin,'loss_categories':[dict(v) for v in loss],
        'rules_fingerprint':env.rules_fingerprint,'policy_stats':dict(stats)}
    return game,trajectory


def reward(game):
    p=game['candidate_seat']
    return 2*int(game['hu'][p]>0)-2*int(game['dealin'][p]>0)+.05*max(-1,min(1,game['scores'][p]/64))


def _episode(task):
    seed,model,max_steps=task
    try:
        game,trajectory=play_game(seed,model,seed%4,training=True,max_steps=max_steps)
        return seed,game,trajectory,None
    except Exception as exc:return seed,None,None,str(exc)


def _positive(value,name):
    if type(value) is not int or value<1:raise ValueError(name+' must be a positive integer')


def train(episodes=256,seed_start=52000,output='artifacts/rl/full/candidate.json',resume=None,
          learning_rate=.03,batch_size=16,workers=4,max_steps=2000,optimizer='adam'):
    for v,n in ((episodes,'episodes'),(batch_size,'batch_size'),(workers,'workers'),(max_steps,'max_steps')):_positive(v,n)
    if not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid learning rate')
    if optimizer not in ('sgd','adam'):raise ValueError('unknown optimizer')
    source=source_fingerprint();fp=RulesConfig().fingerprint();started=time.perf_counter()
    model=F.load_model(resume,fp) if resume else F.new_model(fp)
    metadata=model['training']
    if resume and metadata.get('source_sha256')!=source:raise ValueError('training source changed')
    used=set(metadata['train_seeds']);seeds=list(range(seed_start,seed_start+episodes))
    if used.intersection(seeds):raise ValueError('training seeds overlap attempted games')
    before={k:v.copy() for k,v in model['params'].items()}
    accepted=0;errors=[];scores=[];stats=Counter();norms=[]
    metadata.update(source_sha256=source,algorithm='frozen_batch_episodic_actor_critic',
        reward='2*hu_indicator-2*dealin_indicator+.05*clip(net_score/64)',
        scope='all_legal_opening_call_discard_actions_accept_legal_wins',
        opponent_kind='three_frozen_live_rules',learning_rate=learning_rate,batch_size=batch_size,workers=workers)
    metadata['optimizer']=optimizer
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        for offset in range(0,len(seeds),batch_size):
            batch=seeds[offset:offset+batch_size];used.update(batch)
            tasks=[(seed,model,max_steps) for seed in batch]
            outcomes=list(pool.map(_episode,tasks)) if pool else list(map(_episode,tasks))
            batch_errors=[{'seed':seed,'error':err} for seed,_,_,err in outcomes if err is not None]
            changed=source_fingerprint()!=source
            if changed:batch_errors.append({'error':'source changed during training'})
            if batch_errors:errors.extend(batch_errors)
            else:
                norms.append(F.update(model,[(trajectory,reward(game)) for _,game,trajectory,_ in outcomes],learning_rate,optimizer=optimizer))
                accepted+=len(batch);metadata['episodes']+=len(batch)
                for _,game,_,_ in outcomes:
                    scores.append(game['scores'][game['candidate_seat']]);stats.update(game['policy_stats'])
            metadata.update(train_seeds=sorted(used),last_run={'attempted':offset+len(batch),
                'accepted_games':accepted,'errors':errors,'mean_net_score':statistics.mean(scores) if scores else None,
                'policy_stats':dict(stats),'max_gradient_norm':max(norms,default=0.),
                'parameter_change_norm':math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items())),
                'seconds':time.perf_counter()-started})
            F.save_model(model,output)
            print(json.dumps({'training_attempted':offset+len(batch),'accepted_games':accepted,
                'changed_actions':stats['changed'],'errors':len(errors)}),flush=True)
            if changed:break
    return model


def _pair(task):
    seed,model,max_steps=task
    try:
        a,_=play_game(seed,model,0,max_steps=max_steps)
        b,_=play_game(seed,model,1,max_steps=max_steps)
        return {'seed':seed,'valid':True,'delta':((a['scores'][0]-b['scores'][0])+(b['scores'][1]-a['scores'][1]))/2,'games':[a,b]}
    except Exception as exc:return {'seed':seed,'valid':False,'error':str(exc)}


def evaluate(model_path,pairs=100,seed_start=1001200,output='artifacts/rl/full/evaluation.json',workers=4,max_steps=2000):
    for v,n in ((pairs,'pairs'),(workers,'workers'),(max_steps,'max_steps')):_positive(v,n)
    source=source_fingerprint();fp=RulesConfig().fingerprint();model=F.load_model(model_path,fp)
    if model['training'].get('source_sha256')!=source:raise ValueError('evaluation source differs from training')
    seeds=list(range(seed_start,seed_start+pairs))
    if set(seeds)&set(model['training']['train_seeds']):raise ValueError('evaluation seed overlap')
    started=time.perf_counter();records=[]
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        tasks=[(seed,model,max_steps) for seed in seeds]
        results=pool.map(_pair,tasks) if pool else map(_pair,tasks)
        for result in results:
            records.append(result)
            if len(records)%10==0:print(json.dumps({'evaluation_pairs':len(records),'failed':sum(not r['valid'] for r in records)}),flush=True)
    errors=[{'seed':r['seed'],'error':r['error']} for r in records if not r['valid']]
    if source_fingerprint()!=source:errors.append({'error':'source changed during evaluation'})
    candidate=[];baseline=[];stats=Counter()
    for pair in records:
        if not pair['valid']:continue
        for seat,game in enumerate(pair['games']):
            candidate.append((game['scores'][seat],game['hu'][seat]>0,game['dealin'][seat]>0))
            other=1-seat;baseline.append((game['scores'][other],game['hu'][other]>0,game['dealin'][other]>0))
            stats.update(game['policy_stats'])
    def metrics(rows):
        return {'complete_games':len(rows),'mean_net_score':statistics.mean(r[0] for r in rows) if rows else None,
            'hu_rate':statistics.mean(r[1] for r in rows) if rows else None,'dealin_rate':statistics.mean(r[2] for r in rows) if rows else None}
    result=summarize_pairs(records)
    result.update(valid=not errors and len(records)==pairs,errors=errors,pairs=records,seeds=seeds,
        model_fingerprint=F.fingerprint(model),rules_fingerprint=fp,source_sha256=source,
        baseline_kind='live_rules',candidate_kind='offline_full_actor_critic_v1',
        baseline_time_budgeted=True,
        candidate=metrics(candidate),baseline=metrics(baseline),candidate_policy_stats=dict(stats),
        train_seed_overlap=False,seconds=time.perf_counter()-started,
        scope='experimental simulator; not live-room verification; not eligible for production registry')
    if result['valid']:
        from .goal_metrics import assess
        result['assessment']=assess(result)
    _write_json(output,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    t=sub.add_parser('train');t.add_argument('--episodes',type=int,default=256);t.add_argument('--seed-start',type=int,default=52000)
    t.add_argument('--output',default='artifacts/rl/full/candidate.json');t.add_argument('--resume')
    t.add_argument('--batch-size',type=int,default=16);t.add_argument('--learning-rate',type=float,default=.03)
    t.add_argument('--optimizer',choices=('adam','sgd'),default='adam')
    e=sub.add_parser('evaluate');e.add_argument('--model',dest='model_path',required=True)
    e.add_argument('--pairs',type=int,default=100);e.add_argument('--seed-start',type=int,default=1001200)
    e.add_argument('--output',default='artifacts/rl/full/evaluation.json')
    for c in (t,e):c.add_argument('--workers',type=int,default=4);c.add_argument('--max-steps',type=int,default=2000)
    args=vars(p.parse_args());command=args.pop('command');result={'train':train,'evaluate':evaluate}[command](**args)
    summary=result['training']['last_run'] if command=='train' else {k:v for k,v in result.items() if k not in ('pairs','seeds')}
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    if command=='train' and summary['errors'] or command=='evaluate' and not result['valid']:raise SystemExit(1)


if __name__=='__main__':main()

"""Offline dual-constrained whole-round training and fresh paired evaluation."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
import copy
import hashlib
import json
import math
from pathlib import Path
import statistics
import time
import numpy as np
from . import full_policy as F,full_runner as R,constraint_policy as P,constraint_objective as C
from . import candidate_policy as D
from . import proximal_policy as E
from .rules import RulesConfig
from .runner import _write_json,summarize_pairs


def source_fingerprint():
    digest=hashlib.sha256(R.source_fingerprint().encode())
    for name in ('constraint_objective.py','constraint_policy.py','constraint_runner.py','candidate_policy.py','proximal_policy.py'):
        digest.update(name.encode());digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()


def policy_for_model(model):
    if model.get('schema')==E.VERSION:return E
    if model.get('schema')==P.VERSION:return P
    if model.get('schema') in (D.VERSION,D.NORMALIZED_VERSION):return D
    raise ValueError('unknown constrained policy schema')


def load_model(path,fingerprint):
    path=Path(path)
    if path.stat().st_size>32_000_000:raise ValueError('model too large')
    header=json.loads(path.read_text(encoding='utf8'))
    return policy_for_model(header).load_model(path,fingerprint)


def play_game(seed,model,candidate_seat,training=False,max_steps=2000):
    return R.play_game(seed,model,candidate_seat,training=training,max_steps=max_steps,policy=policy_for_model(model),collect_values=True)


def forecast_metrics(game,records):
    if not records:raise ValueError('no public event forecasts')
    p=game['candidate_seat'];result={'count':len(records)}
    for i,key in enumerate(('hu','dealin')):
        target=int(game[key][p]>0);values=[float(r['value'][i]) for r in records]
        if any(not math.isfinite(v) or not 0<=v<=1 for v in values):raise ValueError('invalid event forecast')
        result[key]={'predicted_mean':statistics.mean(values),'target':target,
            'brier':statistics.mean((v-target)**2 for v in values),
            'log_loss':statistics.mean(-target*math.log(max(v,1e-15))-(1-target)*math.log(max(1-v,1e-15)) for v in values)}
    return result


def _episode(task):
    seed,model,max_steps=task
    try:
        game,records=play_game(seed,model,seed%4,training=True,max_steps=max_steps)
        return seed,game,records,None
    except Exception as exc:return seed,None,None,str(exc)


def _validate_game(game,seed,max_steps):
    if (not isinstance(game,dict) or game.get('seed')!=seed or game.get('candidate_seat')!=seed%4
            or game.get('terminal') is not True or type(game.get('steps')) is not int or not 1<=game['steps']<=max_steps
            or game.get('rules_fingerprint')!=RulesConfig().fingerprint()):raise ValueError('invalid completed training game')
    scores=game.get('scores')
    if (not isinstance(scores,list) or len(scores)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in scores)
            or abs(sum(scores))>1e-9):raise ValueError('invalid training score ledger')
    stats=game.get('policy_stats')
    if (not isinstance(stats,dict) or any(not isinstance(k,str) or type(v) is not int or v<0 for k,v in stats.items())
            or not 1<=stats.get('compared',0)<=game['steps'] or stats.get('changed',0)>stats['compared']):
        raise ValueError('invalid completed-game policy counters')


def train(episodes=256,seed_start=56000,output='artifacts/rl/constrained/candidate.json',resume=None,pretrained=None,
          learning_rate=.01,dual_rate=.1,batch_size=16,workers=4,max_steps=2000,candidate_features=False,normalize_actor=False,proximal=False):
    for v,n in ((episodes,'episodes'),(workers,'workers'),(batch_size,'batch_size'),(max_steps,'max_steps')):R._positive(v,n)
    if not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid learning rate')
    C._number(dual_rate,1e-9,10)
    if resume and pretrained:raise ValueError('choose resume or explicit pretraining conversion')
    source=source_fingerprint();fp=RulesConfig().fingerprint();started=time.perf_counter()
    if resume:
        model=load_model(resume,fp)
        if candidate_features and model['schema'] not in (D.VERSION,D.NORMALIZED_VERSION,E.VERSION):raise ValueError('resume feature schema mismatch')
        if normalize_actor and model['schema'] not in (D.NORMALIZED_VERSION,E.VERSION):raise ValueError('resume actor core mismatch')
        if proximal and model['schema']!=E.VERSION:raise ValueError('resume proximal schema mismatch')
    elif pretrained:
        if proximal:model=E.from_pretrained(D.load_model(pretrained,fp))
        elif normalize_actor:model=D.from_candidate_pretrained(D.load_model(pretrained,fp))
        else:model=D.from_pretrained(P.load_model(pretrained,fp)) if candidate_features else P.from_pretrained(F.load_model(pretrained,fp))
    elif proximal:model=E.new_model(fp)
    else:model=D.new_model(fp,normalize_actor=normalize_actor) if candidate_features or normalize_actor else P.new_model(fp)
    metadata=model['training']
    if resume and metadata.get('source_sha256')!=source:raise ValueError('constrained source changed')
    used=set(metadata['train_seeds']);seeds=list(range(seed_start,seed_start+episodes))
    if used.intersection(seeds):raise ValueError('training seeds overlap pretraining or attempted games')
    metadata.update(source_sha256=source,algorithm='dual_constrained_episodic_actor_critic',
        optimizer='adam',learning_rate=learning_rate,dual_rate=dual_rate,batch_size=batch_size,workers=workers,
        opponent_kind='three_frozen_live_rules',objective='hu>=.90_and_dealin<=.25',
        event_value_targets=['whole_round_hu','whole_round_dealin'])
    metadata.update(policy_schema=model['schema'],action_dimensions=model['params']['actor_action'].shape[0])
    if model['schema']==E.VERSION:metadata.update(algorithm='clipped_multi_epoch_dual_constrained_actor_critic')
    accepted=0;errors=[];stats=Counter();norms=[];outcomes_seen=[];before={k:v.copy() for k,v in model['params'].items()}
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        for offset in range(0,len(seeds),batch_size):
            batch=seeds[offset:offset+batch_size];used.update(batch)
            tasks=[(seed,model,max_steps) for seed in batch]
            outcomes=list(pool.map(_episode,tasks)) if pool else list(map(_episode,tasks))
            batch_errors=[{'seed':seed,'error':err} for seed,_,_,err in outcomes if err is not None]
            changed=source_fingerprint()!=source
            if changed:batch_errors.append({'error':'source changed during constrained training'})
            if not batch_errors:
                try:
                    for seed,game,records,_ in outcomes:
                        _validate_game(game,seed,max_steps)
                        if len(records)!=game['policy_stats']['compared']:raise ValueError('missing public training decisions')
                    games=[g for _,g,_,_ in outcomes]
                    # Compute new weights first, without mutating the sampled objective.
                    next_duals,batch_metrics=C.update(model['constraints'],games,dual_rate)
                    proposed=copy.deepcopy(model)
                    training_rows=[(rs,int(g['hu'][g['candidate_seat']]>0),int(g['dealin'][g['candidate_seat']]>0)) for _,g,rs,_ in outcomes]
                    norm=policy_for_model(proposed).update(proposed,training_rows,learning_rate)
                    batch_stats=Counter()
                    for game in games:batch_stats.update(game['policy_stats'])
                    proposed['constraints']=next_duals
                    proposed['training']['episodes']+=len(batch)
                    proposed['training']['last_batch_constraints']=batch_metrics
                    if source_fingerprint()!=source:
                        changed=True;raise ValueError('source changed before constrained batch commit')
                    model=proposed;metadata=model['training']
                    accepted+=len(batch);norms.append(norm);outcomes_seen.extend(games);stats.update(batch_stats)
                except Exception as exc:batch_errors.append({'error':str(exc)})
            errors.extend(batch_errors)
            metadata.update(train_seeds=sorted(used),last_run={'attempted':offset+len(batch),'accepted_games':accepted,
                'errors':errors,'policy_stats':dict(stats),'constraints':dict(model['constraints']),
                'hu_rate':statistics.mean(g['hu'][g['candidate_seat']]>0 for g in outcomes_seen) if outcomes_seen else None,
                'dealin_rate':statistics.mean(g['dealin'][g['candidate_seat']]>0 for g in outcomes_seen) if outcomes_seen else None,
                'max_gradient_norm':max(norms,default=0.),
                'parameter_change_norm':math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items())),
                'seconds':time.perf_counter()-started})
            P.save_model(model,output)
            print(json.dumps({'training_attempted':offset+len(batch),'accepted_games':accepted,'errors':len(errors),
                'hu_weight':model['constraints']['hu_weight'],'dealin_weight':model['constraints']['dealin_weight']}),flush=True)
            if changed:break
    return model


def _pair(task):
    seed,model,max_steps=task
    try:
        games=[]
        for seat in (0,1):
            game,records=play_game(seed,model,seat,max_steps=max_steps)
            game['event_forecasts']=forecast_metrics(game,records);games.append(game)
        a,b=games
        return {'seed':seed,'valid':True,'delta':((a['scores'][0]-b['scores'][0])+(b['scores'][1]-a['scores'][1]))/2,'games':games}
    except Exception as exc:return {'seed':seed,'valid':False,'error':str(exc)}


def evaluate(model_path,pairs=100,seed_start=1001400,output='artifacts/rl/constrained/evaluation.json',workers=4,max_steps=2000):
    for v,n in ((pairs,'pairs'),(workers,'workers'),(max_steps,'max_steps')):R._positive(v,n)
    source=source_fingerprint();fp=RulesConfig().fingerprint();model=load_model(model_path,fp)
    if model['training'].get('source_sha256')!=source:raise ValueError('constrained source differs from training')
    seeds=list(range(seed_start,seed_start+pairs))
    if set(seeds)&set(model['training']['train_seeds']):raise ValueError('evaluation seed overlap')
    if seed_start<model['training']['evaluation_seed_floor']:raise ValueError('historical or exposed evaluation seeds')
    started=time.perf_counter();records=[]
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        tasks=[(seed,model,max_steps) for seed in seeds]
        results=pool.map(_pair,tasks) if pool else map(_pair,tasks)
        for record in results:
            records.append(record)
            if len(records)%10==0:print(json.dumps({'evaluation_pairs':len(records),'failed':sum(not r['valid'] for r in records)}),flush=True)
    errors=[{'seed':r['seed'],'error':r['error']} for r in records if not r['valid']]
    if source_fingerprint()!=source:errors.append({'error':'constrained source changed during evaluation'})
    candidate=[];baseline=[];stats=Counter();forecasts=[]
    for pair in records:
        if not pair['valid']:continue
        for seat,game in enumerate(pair['games']):
            candidate.append((game['scores'][seat],game['hu'][seat]>0,game['dealin'][seat]>0))
            other=1-seat;baseline.append((game['scores'][other],game['hu'][other]>0,game['dealin'][other]>0))
            stats.update(game['policy_stats']);forecasts.append(game['event_forecasts'])
    def metrics(rows):
        return {'complete_games':len(rows),'mean_net_score':statistics.mean(v[0] for v in rows) if rows else None,
            'hu_rate':statistics.mean(v[1] for v in rows) if rows else None,'dealin_rate':statistics.mean(v[2] for v in rows) if rows else None}
    event_report={key:{name:statistics.mean(f[key][name] for f in forecasts) for name in ('predicted_mean','target','brier','log_loss')} for key in ('hu','dealin')} if forecasts else {}
    result=summarize_pairs(records)
    result.update(valid=not errors and len(records)==pairs,errors=errors,pairs=records,seeds=seeds,
        model_fingerprint=P.fingerprint(model),rules_fingerprint=fp,source_sha256=source,
        baseline_kind='live_rules',candidate_kind=('offline_candidate_proximal_v5' if model['schema']==E.VERSION else 'offline_candidate_normalized_v4' if model['schema']==D.NORMALIZED_VERSION else 'offline_candidate_constrained_v3' if model['schema']==D.VERSION else 'offline_constrained_whole_policy_v2'),baseline_time_budgeted=True,
        candidate=metrics(candidate),baseline=metrics(baseline),candidate_policy_stats=dict(stats),
        event_forecasts_equal_game_weighted=event_report,constraints=dict(model['constraints']),
        train_seed_overlap=False,seconds=time.perf_counter()-started,
        scope='experimental simulator; event estimates not certified real-game probabilities; no production activation')
    if result['valid']:
        from .goal_metrics import assess
        result['assessment']=assess(result)
    _write_json(output,result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    t=sub.add_parser('train');t.add_argument('--episodes',type=int,default=256);t.add_argument('--seed-start',type=int,default=56000)
    t.add_argument('--output',default='artifacts/rl/constrained/candidate.json');t.add_argument('--resume');t.add_argument('--pretrained')
    t.add_argument('--batch-size',type=int,default=16);t.add_argument('--learning-rate',type=float,default=.01);t.add_argument('--dual-rate',type=float,default=.1)
    t.add_argument('--candidate-features',action='store_true',help='v3 public candidate features and structured priors; pretraining source must be v2')
    t.add_argument('--normalize-actor',action='store_true',help='v4 normalized state and centered action path; explicit pretraining source must be v3')
    t.add_argument('--proximal',action='store_true',help='v5 clipped multi-epoch updates; explicit pretraining source must be v4')
    e=sub.add_parser('evaluate');e.add_argument('--model',dest='model_path',required=True);e.add_argument('--pairs',type=int,default=100)
    e.add_argument('--seed-start',type=int,default=1001400);e.add_argument('--output',default='artifacts/rl/constrained/evaluation.json')
    for c in (t,e):c.add_argument('--workers',type=int,default=4);c.add_argument('--max-steps',type=int,default=2000)
    args=vars(p.parse_args());command=args.pop('command');result={'train':train,'evaluate':evaluate}[command](**args)
    summary=result['training']['last_run'] if command=='train' else {k:v for k,v in result.items() if k not in ('pairs','seeds')}
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    if command=='train' and summary['errors'] or command=='evaluate' and not result['valid']:raise SystemExit(1)


if __name__=='__main__':main()

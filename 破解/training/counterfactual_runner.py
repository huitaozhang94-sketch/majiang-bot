"""Offline paired-action complete-game training; branches are labels only."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time
from . import counterfactual_policy as P,proximal_policy as E,constraint_runner as R,constraint_objective as C
from .environment import BloodBattleEnv
from .fast_shanten import offline_acceleration
from .rules import RulesConfig
from .runner import live_baseline_action,_write_json,summarize_pairs


def source_fingerprint():
    digest=hashlib.sha256(R.source_fingerprint().encode())
    for name in ('fast_shanten.py','counterfactual_policy.py','counterfactual_runner.py'):
        digest.update(name.encode());digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()


def reservoir_offer(reservoir,item,seen,limit,rng):
    """Uniform sampling without replacement; materialize a factory only if kept."""
    if seen<=0 or limit<=0:raise ValueError('positive reservoir counts required')
    slot=len(reservoir) if len(reservoir)<limit else rng.randrange(seen)
    if slot>=limit:return False
    value=item() if callable(item) else item
    if slot==len(reservoir):reservoir.append(value)
    else:reservoir[slot]=value
    return True


def _decision(env,model,hero,rng,training):
    obs=env.observe();legal=env.legal_actions()
    if env.current_player!=hero:return live_baseline_action(obs,legal),None,None
    teacher,response=live_baseline_action(obs,legal,with_response=True)
    obs['teacher_analysis']=P.public_analysis(response.get('analysis'))
    index,record=P.choose(model,obs,legal,legal.index(teacher),rng,training=training)
    return legal[index],record,teacher


def _count(stats,stage,action,teacher,record=None):
    stats['compared']+=1;stats['changed']+=int(action!=teacher);stats['stage_'+stage]+=1
    if action!=teacher:stats['changed_'+action['type']]+=1
    if record is not None:
        for key,value in record.get('policy_diagnostics',{}).items():
            if type(value) is not int or value<0:raise ValueError('invalid policy diagnostic')
            stats['diagnostic_'+key]+=value


def _summary(env,hero,steps,stats,seed):
    env.assert_invariants();hu=[0]*4;dealin=[0]*4;loss=[Counter() for _ in range(4)]
    for event in env.events:
        if event.get('type')=='hu':
            hu[event['winner']]+=1
            if not event.get('zimo') and event.get('from') is not None:dealin[event['from']]+=1
    for item in env.ledger:loss[item['payer']][item['reason']]+=item['amount']
    return {'seed':seed,'candidate_seat':hero,'terminal':env.terminal,
        'steps':steps,'scores':list(env.scores),'hu':hu,'dealin':dealin,
        'loss_categories':[dict(v) for v in loss],'rules_fingerprint':env.rules_fingerprint,
        'policy_stats':dict(stats),'execution_profile':P.EXECUTION_PROFILE}


def run_branch(snapshot,action,model,hero,max_steps):
    """Called within worker acceleration context; hidden snapshot stays local."""
    env=copy.deepcopy(snapshot['env']);rng=random.Random();rng.setstate(snapshot['rng_state'])
    steps=snapshot['steps'];stats=Counter(snapshot['stats'])
    if env.current_player!=hero:raise ValueError('branch actor turn mismatch')
    if steps>=max_steps:raise ValueError('branch starts beyond step limit')
    _count(stats,env.stage,action,snapshot['teacher']);env.step(action);steps+=1
    while not env.terminal:
        if steps>=max_steps:raise ValueError('truncated counterfactual branch')
        action,record,teacher=_decision(env,model,hero,rng,True)
        if record is not None:_count(stats,env.stage,action,teacher,record)
        env.step(action);steps+=1
    result=_summary(env,hero,steps,stats,snapshot['seed'])
    result['continuation_rng_fingerprint']=hashlib.sha256(repr(snapshot['rng_state']).encode()).hexdigest()
    return result


def _labels(game,hero):return [int(game['hu'][hero]>0),int(game['dealin'][hero]>0)]


def play_game(seed,model,candidate_seat,training=False,max_steps=2000,collect_branches=False):
    P._config(model)
    if collect_branches and not training:raise ValueError('branches require stochastic on-policy main game')
    hero=candidate_seat;env=BloodBattleEnv(seed)
    rng=random.Random(seed*1009+hero*9176+733)
    reservoir_rng=random.Random(seed*10007+hero*131+541)
    proposal_rng=random.Random(seed*10009+hero*137+547)
    records=[];selected=[];stats=Counter();steps=0;eligible=0
    with offline_acceleration():
        while not env.terminal:
            if steps>=max_steps:raise ValueError('truncated original complete game')
            action,record,teacher=_decision(env,model,hero,rng,training)
            if record is not None:
                record['global_step']=steps;records.append(record)
                if int(record['allowed'].sum())>1:
                    eligible+=1
                    if collect_branches:
                        reservoir_offer(selected,lambda:{'seed':seed,'env':copy.deepcopy(env),'rng_state':rng.getstate(),
                            'steps':steps,'stats':dict(stats),'teacher':copy.deepcopy(teacher),'record_index':len(records)-1},
                            eligible,model['counterfactual']['states_per_game'],reservoir_rng)
                _count(stats,env.stage,action,teacher,record)
            env.step(action);steps+=1
        game=_summary(env,hero,steps,stats,seed)
        batch={'records':records,'hu':_labels(game,hero)[0],'dealin':_labels(game,hero)[1],
            'eligible_states':eligible,'contrasts':[]}
        for snapshot in sorted(selected,key=lambda s:s['record_index']):
            r=records[snapshot['record_index']]
            # Teacher branch is independent of the later alternative draw.
            teacher_game=run_branch(snapshot,snapshot['teacher'],model,hero,max_steps)
            q=P.proposal_probabilities(r['probs'],r['allowed'],r['teacher'],model['counterfactual']['proposal_uniform_mix'])
            j=proposal_rng.choices(range(len(q)),weights=q)[0]
            # Only public action vectors crossed the learner boundary; legal
            # actions are recovered locally from this saved environment.
            alternate=snapshot['env'].legal_actions()[j]
            other_game=run_branch(snapshot,alternate,model,hero,max_steps)
            batch['contrasts'].append({'record_index':snapshot['record_index'],'origin_step':snapshot['steps'],
                'alternative':j,'proposal_probability':float(q[j]),'teacher_outcome':_labels(teacher_game,hero),
                'alternative_outcome':_labels(other_game,hero),'teacher_game':teacher_game,'alternative_game':other_game})
    return game,batch


def validate_training_result(model,game,batch,seed,max_steps):
    R._validate_game(game,seed,max_steps)
    hero=game['candidate_seat']
    if (game.get('execution_profile')!=P.EXECUTION_PROFILE or len(batch['records'])!=game['policy_stats']['compared']
            or [batch['hu'],batch['dealin']]!=_labels(game,hero)):
        raise ValueError('invalid original trajectory labels')
    P._batch_rows(model,[batch])
    for c in batch['contrasts']:
        origin=batch['records'][c['record_index']]['global_step']
        if c.get('origin_step')!=origin:raise ValueError('invalid branch origin')
        for name,label in (('teacher_game','teacher_outcome'),('alternative_game','alternative_outcome')):
            branch=c[name];R._validate_game(branch,seed,max_steps)
            if (branch.get('execution_profile')!=P.EXECUTION_PROFILE or branch['steps']<=origin
                    or c[label]!=_labels(branch,hero)):raise ValueError('invalid complete branch label')
        token=c['teacher_game'].get('continuation_rng_fingerprint')
        if (not isinstance(token,str) or len(token)!=64
                or token!=c['alternative_game'].get('continuation_rng_fingerprint')):
            raise ValueError('branch continuation RNG mismatch')


def _episode(task):
    seed,model,max_steps=task
    try:
        game,batch=play_game(seed,model,seed%4,training=True,max_steps=max_steps,collect_branches=True)
        return seed,game,batch,None
    except Exception as exc:return seed,None,None,str(exc)


def train(episodes=512,seed_start=58400,output='artifacts/rl/counterfactual/candidate.json',pretrained=None,resume=None,
          learning_rate=.003,dual_rate=.1,batch_size=16,workers=4,max_steps=2000,states_per_game=2):
    for v,name in ((episodes,'episodes'),(workers,'workers'),(batch_size,'batch_size'),(max_steps,'max_steps')):R.R._positive(v,name)
    if type(states_per_game) is not int or not 1<=states_per_game<=8:raise ValueError('invalid sampled state count')
    if not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid learning rate')
    C._number(dual_rate,1e-9,10)
    if resume and pretrained:raise ValueError('choose resume or explicit conversion')
    source=source_fingerprint();fp=RulesConfig().fingerprint();started=time.perf_counter()
    if resume:
        model=P.load_model(resume,fp)
        if model['training'].get('source_sha256')!=source:raise ValueError('counterfactual source changed')
        if model['counterfactual']['states_per_game']!=states_per_game:raise ValueError('resume reservoir config changed')
    else:
        model=P.from_pretrained(E.load_model(pretrained,fp)) if pretrained else P.new_model(fp)
        model['counterfactual']['states_per_game']=states_per_game
    P._config(model);metadata=model['training'];used=set(metadata['train_seeds']);seeds=list(range(seed_start,seed_start+episodes))
    if used.intersection(seeds):raise ValueError('training seeds overlap exposed games')
    # Unit API checks exposed1001800; reserve a later block for real strength tests.
    metadata['evaluation_seed_floor']=max(1001900,metadata['evaluation_seed_floor'])
    metadata.update(source_sha256=source,algorithm='clipped_paired_terminal_event_contrasts',optimizer='adam',
        learning_rate=learning_rate,dual_rate=dual_rate,batch_size=batch_size,workers=workers,
        opponent_kind='three_frozen_live_rules',execution_profile=P.EXECUTION_PROFILE,
        objective='hu>=.90_and_dealin<=.25',branch_metrics_scope='training_labels_not_population_games')
    before={k:v.copy() for k,v in model['params'].items()};accepted=0;errors=[];stats=Counter();games_seen=[];norms=[];contrasts=0
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        for offset in range(0,len(seeds),batch_size):
            group=seeds[offset:offset+batch_size];used.update(group);fatal=False
            try:
                tasks=[(s,model,max_steps) for s in group]
                outcomes=list(pool.map(_episode,tasks)) if pool else list(map(_episode,tasks))
            except Exception as exc:
                outcomes=[];fatal=True;errors.append({'error':'worker pool failure: '+str(exc)})
            batch_errors=[{'seed':s,'error':err} for s,_,_,err in outcomes if err is not None]
            changed=source_fingerprint()!=source
            if changed:batch_errors.append({'error':'source changed during branch generation'})
            if not fatal and not batch_errors:
                try:
                    if len(outcomes)!=len(group) or [s for s,_,_,_ in outcomes]!=group:raise ValueError('missing or reordered worker outcomes')
                    for seed,game,batch,_ in outcomes:validate_training_result(model,game,batch,seed,max_steps)
                    original_games=[g for _,g,_,_ in outcomes]
                    next_duals,batch_metrics=C.update(model['constraints'],original_games,dual_rate)
                    proposed=copy.deepcopy(model);norm=P.update(proposed,[b for _,_,b,_ in outcomes],learning_rate)
                    proposed['constraints']=next_duals;proposed['training']['episodes']+=len(group)
                    proposed['training']['last_batch_constraints']=batch_metrics
                    if source_fingerprint()!=source:changed=True;raise ValueError('source changed before atomic commit')
                    model=proposed;metadata=model['training'];accepted+=len(group);norms.append(norm);games_seen.extend(original_games)
                    for _,game,batch,_ in outcomes:stats.update(game['policy_stats']);contrasts+=len(batch['contrasts'])
                except Exception as exc:batch_errors.append({'error':str(exc)})
            errors.extend(batch_errors)
            metadata.update(train_seeds=sorted(used),last_run={'attempted':offset+len(group),'accepted_games':accepted,
                'branch_games_generated':2*contrasts,'contrasts':contrasts,'errors':errors,'policy_stats':dict(stats),
                'constraints':dict(model['constraints']),
                'hu_rate':statistics.mean(g['hu'][g['candidate_seat']]>0 for g in games_seen) if games_seen else None,
                'dealin_rate':statistics.mean(g['dealin'][g['candidate_seat']]>0 for g in games_seen) if games_seen else None,
                'max_gradient_norm':max(norms,default=0.),
                'parameter_change_norm':math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items())),
                'seconds':time.perf_counter()-started})
            P.save_model(model,output)
            print(json.dumps({'training_attempted':offset+len(group),'accepted_games':accepted,
                'branch_games':2*contrasts,'contrasts':contrasts,'errors':len(errors)}),flush=True)
            if fatal or changed:break
    return model


def _pair(task):
    seed,model,max_steps=task
    try:
        games=[]
        for seat in (0,1):
            game,batch=play_game(seed,model,seat,max_steps=max_steps)
            game['event_forecasts']=R.forecast_metrics(game,batch['records']);games.append(game)
        a,b=games
        return {'seed':seed,'valid':True,'delta':((a['scores'][0]-b['scores'][0])+(b['scores'][1]-a['scores'][1]))/2,'games':games}
    except Exception as exc:return {'seed':seed,'valid':False,'error':str(exc)}


def evaluate(model_path,pairs=100,seed_start=1001800,output='artifacts/rl/counterfactual/evaluation.json',workers=4,max_steps=2000):
    for v,name in ((pairs,'pairs'),(workers,'workers'),(max_steps,'max_steps')):R.R._positive(v,name)
    source=source_fingerprint();fp=RulesConfig().fingerprint();model=P.load_model(model_path,fp)
    if model['training'].get('source_sha256')!=source:raise ValueError('counterfactual source differs from training')
    seeds=list(range(seed_start,seed_start+pairs))
    if set(seeds)&set(model['training']['train_seeds']):raise ValueError('evaluation seed overlap')
    if seed_start<model['training']['evaluation_seed_floor']:raise ValueError('historical or exposed evaluation seeds')
    started=time.perf_counter();records=[]
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        tasks=[(s,model,max_steps) for s in seeds]
        results=pool.map(_pair,tasks) if pool else map(_pair,tasks)
        for pair in results:
            records.append(pair)
            if len(records)%10==0:print(json.dumps({'evaluation_pairs':len(records),'failed':sum(not r['valid'] for r in records)}),flush=True)
    errors=[{'seed':r['seed'],'error':r['error']} for r in records if not r['valid']]
    if source_fingerprint()!=source:errors.append({'error':'counterfactual source changed during evaluation'})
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
    result=summarize_pairs(records)
    result.update(valid=not errors and len(records)==pairs,errors=errors,pairs=records,seeds=seeds,
        model_fingerprint=P.fingerprint(model),rules_fingerprint=fp,source_sha256=source,
        baseline_kind='live_rules',candidate_kind='offline_counterfactual_action_v6',baseline_time_budgeted=True,
        execution_profile=P.EXECUTION_PROFILE,candidate=metrics(candidate),baseline=metrics(baseline),
        candidate_policy_stats=dict(stats),constraints=dict(model['constraints']),train_seed_overlap=False,
        event_forecasts_equal_game_weighted={key:{name:statistics.mean(f[key][name] for f in forecasts)
            for name in ('predicted_mean','target','brier','log_loss')} for key in ('hu','dealin')} if forecasts else {},
        seconds=time.perf_counter()-started,scope='experimental simulator; main games only; no production activation')
    if result['valid']:
        from .goal_metrics import assess
        result['assessment']=assess(result)
    _write_json(output,result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    train_parser=sub.add_parser('train');train_parser.add_argument('--episodes',type=int,default=512)
    train_parser.add_argument('--seed-start',type=int,default=58400);train_parser.add_argument('--pretrained');train_parser.add_argument('--resume')
    train_parser.add_argument('--output',default='artifacts/rl/counterfactual/candidate.json')
    train_parser.add_argument('--learning-rate',type=float,default=.003);train_parser.add_argument('--dual-rate',type=float,default=.1)
    train_parser.add_argument('--batch-size',type=int,default=16);train_parser.add_argument('--states-per-game',type=int,default=2)
    eval_parser=sub.add_parser('evaluate');eval_parser.add_argument('--model',dest='model_path',required=True)
    eval_parser.add_argument('--pairs',type=int,default=100);eval_parser.add_argument('--seed-start',type=int,default=1001800)
    eval_parser.add_argument('--output',default='artifacts/rl/counterfactual/evaluation.json')
    for p in (train_parser,eval_parser):p.add_argument('--workers',type=int,default=4);p.add_argument('--max-steps',type=int,default=2000)
    args=vars(parser.parse_args());command=args.pop('command');result={'train':train,'evaluate':evaluate}[command](**args)
    print(json.dumps(result['training']['last_run'] if command=='train' else {k:v for k,v in result.items() if k not in ('pairs','seeds')},indent=2))


if __name__=='__main__':main()

"""Versioned opt-in profit/win-choice training. Never connects to a live game."""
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
from . import profit_policy as P,full_policy as F
from .environment import BloodBattleEnv
from .fast_shanten import offline_acceleration
from .rules import ProfitRulesConfig
from .runner import live_baseline_action,baseline_source_tree_sha256,summarize_pairs,_write_json

EXPOSURE_REGISTRY=Path(__file__).resolve().parents[1]/'artifacts/rl/profit/evaluation-exposure-global.json'


def source_fingerprint():
    digest=hashlib.sha256(baseline_source_tree_sha256('live').encode())
    for name in ('profit_runner.py','profit_policy.py','full_policy.py','candidate_policy.py',
                 'constraint_policy.py','constraint_objective.py','policy.py','fast_shanten.py'):
        digest.update(name.encode());digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()


def _positive(n,name):
    if type(n) is not int or n<1:raise ValueError(name+' must be positive integer')


def _partition(model,split,seeds):
    lo,hi=model['training']['seed_partitions'][split]
    if any(type(s) is not int or not lo<=s<hi for s in seeds):raise ValueError('seed outside '+split+' partition')


def _decision(env,model,hero,rng,training):
    obs=env.observe();legal=env.legal_actions()
    if env.current_player!=hero:return live_baseline_action(obs,legal),None,None,obs
    teacher,response=live_baseline_action(obs,legal,with_response=True)
    obs['teacher_analysis']=P.public_analysis(response.get('analysis'))
    index,record=P.choose(model,obs,legal,legal.index(teacher),rng,training)
    return legal[index],record,teacher,obs


def _count(stats,action,record,teacher,obs):
    stats['compared']+=1;stats['changed']+=int(action!=teacher)
    stats['stage_'+obs['state']['stage']]+=1
    if action!=teacher:stats['changed_'+action['type']]+=1
    if obs['state'].get('win_offer'):
        stats['win_offers']+=1
        stats['accepted_wins' if action['type'] in ('hu','zimo') else 'declined_wins']+=1
        stats['selfdraw_offers' if obs['state']['win_offer']['kind']=='zimo' else 'ron_offers']+=1
        deterministic=obs['legal_actions'][int(record['probs'].argmax())]
        stats['deterministic_win_declines']+=int(deterministic['type'] not in ('hu','zimo'))


def _summary(env,seed,hero,steps,stats):
    env.assert_invariants();hu=[0]*4;dealin=[0]*4;zimo=[0]*4;loss=[Counter() for _ in range(4)]
    for e in env.events:
        if e.get('type')=='hu':
            hu[e['winner']]+=1
            if e['zimo']:zimo[e['winner']]+=1
            else:dealin[e['from']]+=1
    for e in env.ledger:loss[e['payer']][e['reason']]+=e['amount']
    return {'seed':seed,'candidate_seat':hero,'terminal':env.terminal,'steps':steps,'scores':list(env.scores),
        'hu':hu,'dealin':dealin,'zimo':zimo,'loss_categories':[dict(x) for x in loss],
        'rules_fingerprint':env.rules_fingerprint,'policy_stats':dict(stats)}


def _branch(snapshot,first,model,hero,max_steps):
    # Simulator truth is confined to transitions and outcome diagnostics. This
    # is NOT a deployable public-information continuation EV estimate.
    env=copy.deepcopy(snapshot['env']);rng=random.Random();rng.setstate(snapshot['rng'])
    steps=snapshot['steps'];env.step(first);steps+=1
    while not env.terminal:
        if steps>=max_steps:raise ValueError('truncated win comparison')
        action,_,_,_=_decision(env,model,hero,rng,False);env.step(action);steps+=1
    env.assert_invariants()
    return {'terminal':True,'net_score':env.scores[hero],'hu':int(hero in env.winners),'steps':steps}


def play_game(seed,model,candidate_seat,training=False,max_steps=2000,compare_wins=0):
    if type(compare_wins) is not int or not 0<=compare_wins<=8:raise ValueError('invalid comparison limit')
    rules=ProfitRulesConfig(**model['rules']);env=BloodBattleEnv(seed,rules)
    rng=random.Random(seed*1009+candidate_seat*9176+733)
    records=[];offers=[];snapshots=[];stats=Counter();steps=0
    with offline_acceleration():
        while not env.terminal:
            if steps>=max_steps:raise ValueError('truncated complete round')
            action,record,teacher,obs=_decision(env,model,candidate_seat,rng,training)
            if record is not None:
                records.append(record);_count(stats,action,record,teacher,obs)
                if offer:=obs['state'].get('win_offer'):
                    offers.append({'step':steps,'offer':copy.deepcopy(offer),'action':copy.deepcopy(action),
                        'score_before':env.scores[candidate_seat]})
                    if len(snapshots)<compare_wins:
                        legal=env.legal_actions();accept=next(a for a in legal if a['type'] in ('hu','zimo'))
                        choices=[i for i,a in enumerate(legal) if a['type'] not in ('hu','zimo')]
                        decline=legal[max(choices,key=lambda i:record['probs'][i])]
                        snapshots.append({'env':copy.deepcopy(env),'rng':rng.getstate(),'steps':steps,
                                          'accept':accept,'decline':decline})
            env.step(action);steps+=1
        game=_summary(env,seed,candidate_seat,steps,stats);comparisons=[]
        for snapshot in snapshots:
            a=_branch(snapshot,snapshot['accept'],model,candidate_seat,max_steps)
            b=_branch(snapshot,snapshot['decline'],model,candidate_seat,max_steps)
            comparisons.append({'step':snapshot['steps'],'accept':a,'decline':b,
                'decline_action':snapshot['decline'],'decline_minus_accept':b['net_score']-a['net_score'],
                'scope':'simulator_hidden_state_paired_outcomes_not_public_ev'})
    for offer in offers:offer['realized_continuation_net']=game['scores'][candidate_seat]-offer['score_before']
    game.update(win_decisions=offers,win_comparisons=comparisons)
    return game,records


def validate_game(game,records,seed,seat,model,max_steps):
    if (not isinstance(game,dict) or game.get('seed')!=seed or game.get('candidate_seat')!=seat
            or game.get('terminal') is not True or type(game.get('steps')) is not int or not 1<=game['steps']<=max_steps
            or game.get('rules_fingerprint')!=model['rules_fingerprint']):raise ValueError('invalid complete game')
    P.update_constraints(model['constraints'],[game])
    stats=game.get('policy_stats',{})
    if len(records)!=stats.get('compared') or not records or stats.get('changed',0)>len(records):
        raise ValueError('missing public trajectory')
    if len(game.get('win_decisions',[]))!=stats.get('win_offers',0):raise ValueError('win counters mismatch')


def _episode(task):
    seed,model,max_steps=task
    try:
        game,records=play_game(seed,model,seed%4,True,max_steps)
        return seed,game,records,None
    except Exception as exc:return seed,None,None,str(exc)


def _win_policy_change(initial,model,records):
    """Same public training states, fixed legal choices/prior; not strength."""
    before=[];after=[];changed=0
    for r in records:
        pa=P._forward(initial,r['state'],r['actions'],r['teacher'],r['allowed'],r['prior'])[0]
        pb=P._forward(model,r['state'],r['actions'],r['teacher'],r['allowed'],r['prior'])[0]
        wins=(r['actions'][:,F.KINDS.index('hu')]+r['actions'][:,F.KINDS.index('zimo')])>.5
        before.append(float(pa[~wins].sum()));after.append(float(pb[~wins].sum()))
        changed+=int(pa.argmax()!=pb.argmax())
    return {'states':len(records),'deterministic_argmax_changed':changed,
            'mean_decline_probability_before':statistics.mean(before) if before else None,
            'mean_decline_probability_after':statistics.mean(after) if after else None,
            'scope':'re-evaluated public training states; network change is not held-out improvement'}


def train(episodes=64,seed_start=60000,output='artifacts/rl/profit/candidate-60000-64.json',resume=None,pretrained=None,
          rules=None,scope='win_choice',learning_rate=.005,dual_rate=.1,batch_size=16,workers=4,max_steps=2000):
    for v,k in ((episodes,'episodes'),(batch_size,'batch_size'),(workers,'workers'),(max_steps,'max_steps')):_positive(v,k)
    if not math.isfinite(learning_rate) or learning_rate<=0 or not math.isfinite(dual_rate) or not 0<dual_rate<=10:
        raise ValueError('invalid learning rates')
    if resume and pretrained:raise ValueError('choose resume or explicit pretraining transfer')
    output=Path(output)
    if output.exists() and (resume is None or Path(resume).resolve()!=output.resolve()):raise ValueError('versioned output already exists')
    config=ProfitRulesConfig(**rules) if isinstance(rules,dict) else rules
    parent=resume or pretrained
    model=P.load_model(parent,config.fingerprint() if config else None) if parent else P.new_model(config or ProfitRulesConfig(),scope=scope)
    if pretrained:
        previous=model['training'];old_source=previous.get('source_sha256','')
        if not isinstance(old_source,str) or len(old_source)!=64 or any(c not in '0123456789abcdef' for c in old_source):
            raise ValueError('pretraining source fingerprint missing')
        lineage={'model_fingerprint':P.fingerprint(model),'source_sha256':old_source,
            'episodes':previous['episodes'],'optimizer_reset':True,'dual_state_preserved':True,
            'ancestor':copy.deepcopy(previous.get('pretraining')),
            'transfer':'explicit_same_schema_and_rules_parameter_transfer_across_source_versions'}
        # Include independently recorded public-root sampling seeds as exposure,
        # without relabelling root continuations as complete opening games.
        prior_seeds=set(previous['train_seeds'])
        prior_seeds.update(previous.get('real_case_curriculum',{}).get('seeds',[]))
        if any(type(s) is not int for s in prior_seeds):raise ValueError('invalid pretraining seeds')
        model['training'].update(episodes=0,train_seeds=sorted(prior_seeds),pretraining=lineage)
        model['training'].pop('last_run',None)
        model.pop('optimizer_state',None);model.pop('optimizer_kind',None);model.pop('fingerprint',None)
    source=source_fingerprint();meta=model['training'];seeds=list(range(seed_start,seed_start+episodes))
    _partition(model,'train',seeds)
    if set(seeds)&set(meta['train_seeds']):raise ValueError('training seed overlap')
    if resume and meta.get('source_sha256')!=source:raise ValueError('training source changed; new version required')
    before={k:v.copy() for k,v in model['params'].items()};initial=copy.deepcopy(model);win_rows=[]
    used=set(meta['train_seeds']);games=[];errors=[];norms=[];started=time.perf_counter()
    meta.update(source_sha256=source,workers=workers,batch_size=batch_size,learning_rate=learning_rate,dual_rate=dual_rate,
                opponent_kind='three_frozen_live_rules',baseline_time_budgeted=True)
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        for offset in range(0,len(seeds),batch_size):
            batch=seeds[offset:offset+batch_size];used.update(batch)
            tasks=[(s,model,max_steps) for s in batch]
            results=list(pool.map(_episode,tasks)) if pool else list(map(_episode,tasks))
            failed=[{'seed':s,'error':err} for s,_,_,err in results if err is not None]
            changed=source_fingerprint()!=source
            if changed:failed.append({'error':'source changed during training'})
            if not failed:
                try:
                    for s,g,rs,_ in results:validate_game(g,rs,s,s%4,model,max_steps)
                    batch_games=[g for _,g,_,_ in results]
                    next_constraints,batch_metrics=P.update_constraints(model['constraints'],batch_games,dual_rate)
                    proposed=copy.deepcopy(model)
                    norm=P.update(proposed,[(rs,g['scores'][g['candidate_seat']],int(g['hu'][g['candidate_seat']]>0),
                                             int(g['dealin'][g['candidate_seat']]>0)) for _,g,rs,_ in results],learning_rate)
                    if source_fingerprint()!=source:changed=True;raise ValueError('source changed before commit')
                    proposed['constraints']=next_constraints;proposed['training']['episodes']+=len(batch)
                    proposed['training']['last_batch']=batch_metrics
                    model=proposed;meta=model['training'];games.extend(batch_games);norms.append(norm)
                    win_rows.extend(r for _,_,rs,_ in results for r in rs if r.get('has_win_offer'))
                    output.parent.mkdir(parents=True,exist_ok=True)
                    with output.with_suffix('.games.jsonl').open('a',encoding='utf8') as journal:
                        for g in batch_games:journal.write(json.dumps(g,ensure_ascii=False,allow_nan=False)+'\n')
                except Exception as exc:failed.append({'error':str(exc)})
            errors.extend(failed);stats=Counter()
            for g in games:stats.update(g['policy_stats'])
            meta.update(train_seeds=sorted(used),last_run={'attempted':offset+len(batch),'accepted_games':len(games),'errors':errors,
                'mean_net_score':statistics.mean(g['scores'][g['candidate_seat']] for g in games) if games else None,
                'hu_rate':statistics.mean(g['hu'][g['candidate_seat']]>0 for g in games) if games else None,
                'dealin_rate':statistics.mean(g['dealin'][g['candidate_seat']]>0 for g in games) if games else None,
                'win_offers':stats['win_offers'],'declined_wins':stats['declined_wins'],'policy_stats':dict(stats),
                'parameter_change_norm':math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items())),
                'actor_parameter_change_norm':math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items() if k.startswith('actor_'))),
                'critic_parameter_change_norm':math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items() if k.startswith('value_'))),
                'win_policy_change':_win_policy_change(initial,model,win_rows),
                'max_gradient_norm':max(norms,default=0.),'seconds':time.perf_counter()-started})
            P.save_model(model,output)
            print(json.dumps({'attempted':offset+len(batch),'accepted':len(games),'errors':len(errors),
                'offers':stats['win_offers'],'declined':stats['declined_wins']}),flush=True)
            if changed:break
    return model


def _interval(values):
    mean=statistics.mean(values)
    radius=1.96*statistics.stdev(values)/math.sqrt(len(values)) if len(values)>1 else None
    return {'mean':mean,'ci95':([mean-radius,mean+radius] if radius is not None else None),
            'method':'normal approximation over independent paired-seed means; small samples not certification'}


def assess(pairs,aggregate_games=None,aggregate_target=250):
    if not pairs or any(p.get('valid') is not True or len(p.get('games',[]))!=2 for p in pairs):raise ValueError('invalid paired assessment')
    if aggregate_games is not None:_positive(aggregate_games,'aggregate_games')
    if type(aggregate_target) not in (int,float) or not math.isfinite(aggregate_target):raise ValueError('invalid score target')
    wins=deals=0;net=[];seeds=set()
    for pair in pairs:
        if pair['seed'] in seeds:raise ValueError('repeated pair')
        seeds.add(pair['seed']);ns=[]
        for seat,g in enumerate(pair['games']):
            if g.get('terminal') is not True or g.get('seed')!=pair['seed'] or g.get('candidate_seat')!=seat:raise ValueError('incomplete game')
            wins+=g['hu'][seat]>0;deals+=g['dealin'][seat]>0;ns.append(g['scores'][seat])
        net.append(statistics.mean(ns))
    hu=wins/(2*len(pairs));dealin=deals/(2*len(pairs));radius=math.sqrt(math.log(40)/(2*len(pairs)))
    interval=_interval(net);ci=interval['ci95']
    estimate=interval['mean']*aggregate_games if aggregate_games else None
    aggregate={'games':aggregate_games,'target':aggregate_target,'estimate':estimate,
        'ci95':[v*aggregate_games for v in ci] if ci and aggregate_games else None,
        'point_target_met':estimate>=aggregate_target if estimate is not None else None,
        'ci95_lower_meets_target':ci[0]*aggregate_games>=aggregate_target if ci and aggregate_games else None,
        'historical_counterfactual_verified':False,'units':'experimental_base_score_units',
        'score_definition':'net final ledger score, including all win/kong/draw-settlement receipts and payments',
        'scope':'simulation mean scaled by explicitly supplied game count; live room units and historical decisions unverified'}
    return {'scope':'simulation','games':len(pairs)*2,'paired_seeds':len(pairs),'target_hu_rate':.8,'target_dealin_rate':.3,
        'hu_rate':hu,'dealin_rate':dealin,'point_event_targets_met':hu>=.8 and dealin<=.3,
        'conservative_hu_lower':max(0.,hu-radius),'conservative_dealin_upper':min(1.,dealin+radius),
        'conservative_event_targets_met':hu-radius>=.8 and dealin+radius<=.3,
        'event_interval_method':'paired-seed Hoeffding, joint >=95% under independent seeds',
        'net_score_per_game':interval,'aggregate_score':aggregate,'real_game_verification':False}


def _pair(task):
    seed,model,max_steps,compare_wins=task
    try:
        games=[]
        for seat in (0,1):
            g,rs=play_game(seed,model,seat,max_steps=max_steps,compare_wins=compare_wins)
            validate_game(g,rs,seed,seat,model,max_steps);games.append(g)
        a,b=games
        return {'seed':seed,'valid':True,'delta':((a['scores'][0]-b['scores'][0])+(b['scores'][1]-a['scores'][1]))/2,'games':games}
    except Exception as exc:return {'seed':seed,'valid':False,'error':str(exc)}


def _reserve_evaluation(model_path,model,source,split,seeds):
    """Shared across model directories. Exclusive reservation prevents races.

    A crashed reservation leaves a lock and fails closed rather than silently
    treating consumed final-test seeds as fresh.
    """
    exposure=EXPOSURE_REGISTRY;exposure.parent.mkdir(parents=True,exist_ok=True)
    lock=exposure.with_suffix('.lock')
    try:handle=lock.open('x',encoding='utf8')
    except FileExistsError:raise ValueError('shared evaluation registry locked by another reservation')
    try:
        with handle:
            seen=json.loads(exposure.read_text(encoding='utf8')) if exposure.exists() else []
            fresh=not set(seeds)&{s for r in seen for s in r['seeds']}
            if split=='test' and not fresh:raise ValueError('test seeds already exposed; choose untouched seeds')
            seen.append({'split':split,'seeds':seeds,'model_path':str(Path(model_path).resolve()),
                         'model_fingerprint':P.fingerprint(model),'source_sha256':source})
            temp=exposure.with_suffix('.tmp');_write_json(temp,seen);temp.replace(exposure)
    finally:lock.unlink()
    return fresh


def evaluate(model_path,pairs=100,seed_start=2000000,output='artifacts/rl/profit/validation-2000000.json',
             workers=4,max_steps=2000,split='validation',aggregate_games=None,aggregate_target=250,compare_wins=1):
    for v,k in ((pairs,'pairs'),(workers,'workers'),(max_steps,'max_steps')):_positive(v,k)
    if split not in ('validation','test'):raise ValueError('invalid evaluation split')
    if aggregate_games is not None:_positive(aggregate_games,'aggregate_games')
    model=P.load_model(model_path);source=source_fingerprint();seeds=list(range(seed_start,seed_start+pairs))
    _partition(model,split,seeds)
    if set(seeds)&set(model['training']['train_seeds']):raise ValueError('train seed overlap')
    if model['training'].get('source_sha256')!=source:raise ValueError('evaluation source differs from training')
    # Burn test seeds before work, including failed runs. Checkpoints stay immutable.
    fresh=_reserve_evaluation(model_path,model,source,split,seeds)
    started=time.perf_counter();results=[]
    with (ProcessPoolExecutor(max_workers=workers) if workers>1 else nullcontext(None)) as pool:
        tasks=[(s,model,max_steps,compare_wins) for s in seeds]
        for r in (pool.map(_pair,tasks) if pool else map(_pair,tasks)):
            results.append(r)
            if len(results)%10==0:print(json.dumps({'evaluation_pairs':len(results),'failed':sum(not x['valid'] for x in results)}),flush=True)
    errors=[{'seed':r['seed'],'error':r['error']} for r in results if not r['valid']]
    if source_fingerprint()!=source:errors.append({'error':'source changed during evaluation'})
    valid=[r for r in results if r['valid']];stats=Counter();candidate=[];baseline=[];comparisons=[]
    for pair in valid:
        for seat,g in enumerate(pair['games']):
            candidate.append((g['scores'][seat],g['hu'][seat]>0,g['dealin'][seat]>0,g['zimo'][seat]>0))
            other=1-seat;baseline.append((g['scores'][other],g['hu'][other]>0,g['dealin'][other]>0,g['zimo'][other]>0))
            stats.update(g['policy_stats']);comparisons.extend(g['win_comparisons'])
    def metrics(rows):
        return {'complete_games':len(rows),'mean_net_score':statistics.mean(v[0] for v in rows) if rows else None,
            **{key:statistics.mean(v[i] for v in rows) if rows else None for i,key in enumerate(('hu_rate','dealin_rate','zimo_rate'),1)}}
    result=summarize_pairs(results)
    result.update(valid=not errors and len(results)==pairs,errors=errors,pairs=results,seeds=seeds,split=split,
        fresh_evaluation_seeds=fresh,model_fingerprint=P.fingerprint(model),rules_fingerprint=model['rules_fingerprint'],
        exposure_registry=str(EXPOSURE_REGISTRY),test_seed_registry_scope='workspace_global_cross_model_cross_directory',
        rules=model['rules'],source_sha256=source,baseline_kind='live_rules',baseline_time_budgeted=True,
        candidate_kind=P.VERSION,candidate=metrics(candidate),baseline=metrics(baseline),candidate_policy_stats=dict(stats),
        win_comparison={'count':len(comparisons),'mean_decline_minus_accept':statistics.mean(r['decline_minus_accept'] for r in comparisons) if comparisons else None,
            'scope':'first win offers on simulator trajectories; same-hidden-state paired outcomes, not deployable public EV'},
        constraints=model['constraints'],seconds=time.perf_counter()-started,train_seed_overlap=False,
        scope='experimental simulation; no historical counterfactual validation; no production activation')
    if result['valid']:result['assessment']=assess(results,aggregate_games,aggregate_target)
    _write_json(output,result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    t=sub.add_parser('train');t.add_argument('--episodes',type=int,default=64);t.add_argument('--seed-start',type=int,default=60000)
    t.add_argument('--output',default='artifacts/rl/profit/candidate-60000-64.json');t.add_argument('--resume')
    t.add_argument('--pretrained',help='explicit same-schema/rules transfer; preserve parent provenance and seeds, reset Adam')
    t.add_argument('--rules',help='JSON ProfitRulesConfig; unknown passed-win/cap assumptions must be explicit')
    t.add_argument('--scope',choices=('win_choice','all'),default='win_choice');t.add_argument('--learning-rate',type=float,default=.005)
    t.add_argument('--dual-rate',type=float,default=.1);t.add_argument('--batch-size',type=int,default=16)
    e=sub.add_parser('evaluate');e.add_argument('--model',dest='model_path',required=True);e.add_argument('--pairs',type=int,default=100)
    e.add_argument('--seed-start',type=int,default=2000000);e.add_argument('--split',choices=('validation','test'),default='validation')
    e.add_argument('--aggregate-games',type=int);e.add_argument('--aggregate-target',type=float,default=250)
    e.add_argument('--compare-wins',type=int,default=1);e.add_argument('--output',default='artifacts/rl/profit/validation-2000000.json')
    for p in (t,e):p.add_argument('--workers',type=int,default=4);p.add_argument('--max-steps',type=int,default=2000)
    args=vars(parser.parse_args());command=args.pop('command')
    if command=='train' and args.get('rules'):args['rules']=json.loads(Path(args['rules']).read_text(encoding='utf8'))
    result={'train':train,'evaluate':evaluate}[command](**args)
    summary=result['training']['last_run'] if command=='train' else {k:v for k,v in result.items() if k not in ('pairs','seeds')}
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
    if (command=='train' and summary['errors']) or (command=='evaluate' and not result['valid']):raise SystemExit(1)


if __name__=='__main__':main()

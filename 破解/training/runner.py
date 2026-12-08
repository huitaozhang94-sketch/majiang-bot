"""Reproducible offline episodic learning and held-out paired-seat evaluation.

python -m training.runner train --episodes 100 --output artifacts/rl/candidate.json
python -m training.runner evaluate --model artifacts/rl/candidate.json --pairs 100 --output artifacts/rl/evaluation.json

Each held-out seed runs candidate at seats 0 and 1 in separate games; all other
seats use frozen baseline. Delta averages candidate minus baseline score at the
same two seats under the same seed. CI resamples whole seed pairs (never seats).
Failed/truncated games invalidate their entire pair and never enter metrics.
"""
import argparse
import copy
import hashlib
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import json
import math
from pathlib import Path
import random
import statistics
import time
from .policy import (new_model, load_model, save_model, choose_action,
    discard_candidates, probabilities, reinforce_update, model_fingerprint, tile_code,has_decision_profile)


def baseline_revision(kind):
    if kind=='live':
        from srv.license_server import _source_revision
        return _source_revision()
    return baseline_source_tree_sha256(kind)


def baseline_source_tree_sha256(kind):
    root=Path(__file__).resolve().parents[1]
    paths=sorted((root/'srv').glob('*.py'))+sorted((root/'engine').glob('*.py')) if kind=='live' else [Path(__file__).with_name('policy.py')]
    paths=sorted(set(paths+[Path(__file__).with_name(name) for name in ('environment.py','rules.py','runner.py')]))
    digest=hashlib.sha256()
    for path in paths:
        digest.update(str(path.relative_to(root)).replace('\\','/').encode());digest.update(path.read_bytes())
    return digest.hexdigest()


def map_live_action(response, legal_actions):
    kind=response.get('action_type')
    def label_code(label):
        match=re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)',str(label))
        if not match:raise ValueError('invalid live tile label: '+str(label))
        return tile_code({'suit':match[1],'rank':int(match[2])})
    if kind in ('dingquewan','dingquetong','dingquetiao'):
        proposal={'type':'dingque','suit':('dingquewan','dingquetong','dingquetiao').index(kind)}
    elif kind=='dingque':proposal={'type':'dingque','suit':response.get('suit')}
    elif kind=='huanpai':proposal={'type':kind,'tiles':sorted(label_code(t) for t in response.get('huanpai_tiles',[]))}
    elif kind in ('discard','peng','gang'):
        proposal={'type':kind,'tile':label_code(response.get('tile_label'))}
        if kind=='gang' and response.get('gang_kind') is not None:proposal['kind']=response['gang_kind']
    elif kind in ('hu','zimo','guo'):proposal={'type':kind}
    else:raise ValueError('live baseline returned unsupported/wait action: '+str(response))
    matches=[a for a in legal_actions if all(a.get(k)==v for k,v in proposal.items())]
    if len(matches)!=1:raise ValueError('live baseline action is illegal or ambiguous: '+str(proposal))
    return matches[0]


def live_baseline_action(observation, legal_actions, model=None, training_rng=None, trajectory=None, stats=None, *, with_response=False):
    """Translate public simulator observation; never inspect concealed env state."""
    srv=str(Path(__file__).resolve().parents[1]/'srv')
    if srv not in sys.path:sys.path.insert(0,srv)
    from srv import decider as C
    body=copy.deepcopy(observation);state=body['state'];own=state.get('my_index',0)
    body['use_rl']=False;state['use_rl']=False
    state['dingque_suit']=state.get('dingque_suit',state.get('dingque'))
    state['pending_tile']=state.get('pending_tile',state.get('current_tile'))
    state['last_discard_player']=state.get('pending_source')
    def seat_map(value):return {str(i):x for i,x in enumerate(value)} if isinstance(value,list) else (value or {})
    state['discards']=seat_map(state.get('discards'));state['dingque_suits']=seat_map(state.get('dingque_suits'))
    # The current environment supplies physical river separately from history.
    # Older external observations without it retain the original fallback.
    if not isinstance(state.get('river'),list):
        state['river']=[t for river in state['discards'].values() for t in river]
    def melds(values,kinds,seat):
        result=[]
        for i,meld in enumerate(values or []):
            if isinstance(meld,dict):result.append(meld);continue
            kind=kinds[i] if i<len(kinds) else ('peng' if len(meld)==3 else 'gang')
            result.append({'type':'peng' if kind=='peng' else 'gang','tiles':meld,'gang_kind':kind,'kind':kind,'concealed':kind=='an',
                           'from_who':seat if kind=='an' else None})
        return result
    state['melds']=melds(state.get('melds'),state.get('meld_kinds',[]),own)
    opponents=seat_map(state.get('opponent_melds'));kinds=seat_map(state.get('opponent_meld_kinds'))
    state['opponent_melds']={seat:melds(ms,kinds.get(seat,[]),int(seat) if str(seat) in ('0','1','2','3') else None)
                             for seat,ms in opponents.items() if str(seat)!=str(own)}
    # Offline injection exercises exactly the production action path. Registry
    # approval is deliberately bypassed here, never in the live server.
    if model is None:response=C.decide_state(body)
    else:
        body['use_rl']=True;state['use_rl']=True
        context={'model':model,'status':{'requested':True,'used':False}}
        if training_rng is not None:context['_training_rng']=training_rng
        if trajectory is not None:context['_trajectory']=trajectory
        if stats is not None:context['_stats']=stats
        response=C._decide_state(body,rl_context=context)
        if stats is not None and has_decision_profile(model):
            # The profile can change the rule baseline before the rank hook.
            # Counterfactual comparison uses the identical public snapshot;
            # this audit is offline only, never enabled by request fields.
            original=C._decide_state(dict(body,use_rl=False))
            keys=('action_type','tile_label','gang_kind','huanpai_tiles')
            stats['profile_compared']=stats.get('profile_compared',0)+1
            stats['profile_changed']=stats.get('profile_changed',0)+int(
                any(response.get(k)!=original.get(k) for k in keys))
    action=map_live_action(response,legal_actions)
    return (action,response) if with_response else action


def _write_json(path, data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')


def play_game(seed, model, candidate_seat, *, training=False, max_steps=2000, rules=None, baseline='shape'):
    from .environment import BloodBattleEnv
    env=BloodBattleEnv(seed=seed,rules=rules)
    rng=random.Random(seed*1009+candidate_seat*9176+733)
    trajectory=[];steps=0;policy_stats={}
    while not env.terminal:
        if steps>=max_steps:raise RuntimeError('truncated game: step limit')
        actions=env.legal_actions();obs=env.observe()
        if env.current_player==candidate_seat and model is not None:
            if baseline=='live':
                action=live_baseline_action(obs,actions,model=model,
                    training_rng=rng if training else None,
                    trajectory=trajectory if training else None,stats=policy_stats)
            elif training and not any(a['type'] in ('hu','zimo') for a in actions):
                candidates,vectors=discard_candidates(obs,actions)
                if candidates:
                    probs=probabilities(model,vectors)
                    selected=rng.choices(range(len(candidates)),weights=probs)[0]
                    trajectory.append((vectors,selected,probs));action=candidates[selected]
                else:action=choose_action(obs,actions)
            else:action=choose_action(obs,actions,model,rng,deterministic=True)
        else:action=live_baseline_action(obs,actions) if baseline=='live' else choose_action(obs,actions)
        env.step(action);steps+=1
    env.assert_invariants()
    if len(env.scores)!=4 or any(not math.isfinite(s) for s in env.scores) or abs(sum(env.scores))>1e-8:
        raise RuntimeError('invalid terminal zero-sum scores')
    hu=[0]*4;dealin=[0]*4;loss=[Counter() for _ in range(4)]
    for event in env.events:
        if event.get('type')=='hu':
            hu[event['winner']]+=1
            if not event.get('zimo') and event.get('from') is not None:dealin[event['from']]+=1
    for payment in getattr(env,'ledger',[]):
        payer=payment.get('payer',payment.get('from'))
        if payer is not None:loss[payer][payment.get('reason','unknown')]+=payment.get('amount',0)
    return {'seed':seed,'candidate_seat':candidate_seat,'scores':list(env.scores),'hu':hu,
        'dealin':dealin,'loss_categories':[dict(x) for x in loss], 'steps':steps,
        'terminal':True,'rules_fingerprint':env.rules_fingerprint,'policy_stats':policy_stats},trajectory


def train(*, episodes=100, seed_start=0, output='artifacts/rl/candidate.json', resume=None,
          learning_rate=.03, max_steps=2000, rules=None):
    from .environment import BloodBattleEnv
    if episodes<1 or learning_rate<=0 or not math.isfinite(learning_rate):raise ValueError('invalid training arguments')
    fingerprint=BloodBattleEnv(seed=seed_start,rules=rules).rules_fingerprint
    model=load_model(resume,fingerprint) if resume else new_model(fingerprint)
    if model.get('policy_kind')=='rule_residual_v1':raise ValueError('shape training cannot resume residual model; use train-live')
    used=set(model['training'].get('train_seeds',[]))
    seeds=list(range(seed_start,seed_start+episodes))
    if used.intersection(seeds):raise ValueError('resume seeds overlap already attempted training seeds')
    errors=[];scores=[];before=list(model['weights']);started=time.perf_counter()
    for index,seed in enumerate(seeds):
        used.add(seed)
        try:
            game,trajectory=play_game(seed,model,seed%4,training=True,max_steps=max_steps,rules=rules)
            score=game['scores'][seed%4]
            reinforce_update(model,trajectory,score/32.,learning_rate)
            model['training']['episodes']+=1;scores.append(score)
        except Exception as exc:
            errors.append({'seed':seed,'error':str(exc)})
        if (index+1)%10==0:print(json.dumps({'training_attempted':index+1,'valid':len(scores),'errors':len(errors)}),flush=True)
    model['training'].update(train_seeds=sorted(used), learning_rate=learning_rate,
        last_run={'valid_games':len(scores),'errors':errors,'mean_net_score':statistics.mean(scores) if scores else None,
                  'weights_changed':model['weights']!=before,'seconds':time.perf_counter()-started})
    save_model(model,output)
    return model


def _train_live_episode(task):
    seed,model,max_steps,rules=task
    try:
        game,trajectory=play_game(seed,model,seed%4,training=True,max_steps=max_steps,rules=rules,baseline='live')
        return seed,game,trajectory,None
    except Exception as exc:return seed,None,None,str(exc)


def episode_reward(game,seat,objective='net_score'):
    if objective=='net_score':return game['scores'][seat]/32.
    if objective=='win_safety':
        return (2.*int(game['hu'][seat]>0)-2.*int(game['dealin'][seat]>0)
                +.05*max(-1.,min(1.,game['scores'][seat]/64.)))
    raise ValueError('unknown training objective')


def train_live(*,episodes=100,seed_start=0,output='artifacts/rl-residual/candidate.json',resume=None,
               learning_rate=.03,batch_size=8,workers=4,max_steps=2000,rules=None,objective='net_score'):
    """Freeze each batch, then apply its mean terminal-return policy gradient.

    All actions and opponents run the real rules; only the private rank hook
    samples. Failed batches consume seeds but do not contribute any update.
    """
    from .environment import BloodBattleEnv
    from .policy import new_residual_model
    if objective not in ('net_score','win_safety'):raise ValueError('unknown training objective')
    if any(type(x) is not int or x<1 for x in (episodes,batch_size,workers)) or not math.isfinite(learning_rate) or learning_rate<=0:
        raise ValueError('invalid live training arguments')
    fingerprint=BloodBattleEnv(seed=seed_start,rules=rules).rules_fingerprint
    model=load_model(resume,fingerprint) if resume else new_residual_model(fingerprint)
    if model.get('policy_kind')!='rule_residual_v1':
        raise ValueError('legacy shape model cannot resume live residual training; use a new output directory')
    used=set(model['training'].get('train_seeds',[]));seeds=list(range(seed_start,seed_start+episodes))
    if used.intersection(seeds):raise ValueError('resume seeds overlap already attempted training seeds')
    revision=baseline_revision('live');before=list(model['weights']);started=time.perf_counter()
    errors=[];scores=[];policy_stats=Counter();accepted_games=0;updated_batches=0
    with ExitStack() as stack:
        pool=stack.enter_context(ProcessPoolExecutor(max_workers=workers)) if workers>1 else None
        for offset in range(0,episodes,batch_size):
            batch=seeds[offset:offset+batch_size];used.update(batch)
            # No mutation until every trajectory from this frozen snapshot returns.
            tasks=[(seed,copy.deepcopy(model),max_steps,rules) for seed in batch]
            outcomes=list(pool.map(_train_live_episode,tasks)) if pool else list(map(_train_live_episode,tasks))
            batch_errors=[];scaled=[]
            for seed,game,trajectory,error in outcomes:
                if error is not None:
                    batch_errors.append({'seed':seed,'error':error});continue
                score=game['scores'][seed%4];scores.append(score);policy_stats.update(game.get('policy_stats',{}))
                reward=episode_reward(game,seed%4,objective)
                # E[R * grad log pi] is linear in the feature differences. Scaling
                # the recorded vectors preserves exact per-episode probabilities.
                for vectors,chosen,probs in trajectory:
                    scaled.append(([[x*reward for x in vector] for vector in vectors],chosen,probs))
            changed=baseline_revision('live')!=revision
            if changed:batch_errors.append({'error':'baseline source changed during live training'})
            if batch_errors:errors.extend(batch_errors)
            else:
                reinforce_update(model,scaled,1.,learning_rate/len(batch))
                model['training']['episodes']+=len(batch);accepted_games+=len(batch);updated_batches+=1
            print(json.dumps({'training_attempted':offset+len(batch),'complete_games':len(scores),
                'accepted_games':accepted_games,'updated_batches':updated_batches,'errors':len(errors)}),flush=True)
            if changed:break
    model['training'].update(train_seeds=sorted(used),learning_rate=learning_rate,batch_size=batch_size,
        workers=workers,opponent_kind='live_rules',baseline_revision=revision,
        algorithm='batched_episodic_REINFORCE',objective=objective,
        reward=('2*hu_indicator - 2*dealin_indicator + .05*clipped_net_score/64' if objective=='win_safety' else 'terminal_net_score / 32'),
        last_run={'valid_games':len(scores),'accepted_games':accepted_games,'updated_batches':updated_batches,
                  'errors':errors,'mean_net_score':statistics.mean(scores) if scores else None,
                  'weights_changed':model['weights']!=before,'policy_stats':dict(policy_stats),
                  'seconds':time.perf_counter()-started})
    save_model(model,output)
    return model


def summarize_pairs(pairs):
    values=[p['delta'] for p in pairs if p['valid']]
    mean=statistics.mean(values) if values else None
    ci=None
    if len(values)>=2:
        rng=random.Random(88421)
        estimates=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(2000))
        ci=[estimates[49],estimates[1949]]
    return {'valid_pairs':len(values),'complete_pairs':len(values),'failed_pairs':len(pairs)-len(values),
        'mean_paired_net_score_delta':mean,'mean_net_difference':mean, 'ci95':ci,
        'ci_method':'2000-replicate paired-seed percentile bootstrap; exploratory for small n',
        'promotion_approved':None}


def _evaluate_pair(task):
    seed,model,max_steps,rules,baseline=task
    try:
        a,_=play_game(seed,model,0,max_steps=max_steps,rules=rules,baseline=baseline)
        b,_=play_game(seed,model,1,max_steps=max_steps,rules=rules,baseline=baseline)
        return seed,a,b,None
    except Exception as exc:
        return seed,None,None,str(exc)


def evaluate(*, model_path, pairs=100, seed_start=1000000, output='artifacts/rl/evaluation.json',max_steps=2000,rules=None,baseline='shape',workers=1):
    from .environment import BloodBattleEnv
    if pairs<1:raise ValueError('pairs must be positive')
    if baseline not in ('shape','live'):raise ValueError('unknown baseline')
    if type(workers) is not int or workers<1:raise ValueError('workers must be a positive integer')
    revision=baseline_revision(baseline)
    source_tree=baseline_source_tree_sha256(baseline)
    fingerprint=BloodBattleEnv(seed=seed_start,rules=rules).rules_fingerprint
    model=load_model(model_path,fingerprint)
    if model.get('policy_kind')=='rule_residual_v1' and baseline!='live':
        raise ValueError('residual models require live baseline evaluation')
    seeds=list(range(seed_start,seed_start+pairs))
    if set(seeds).intersection(model['training'].get('train_seeds',[])):raise ValueError('held-out seeds overlap training seeds')
    records=[];errors=[];candidate_scores=[];baseline_scores=[];hu=[];dealin=[];loss=Counter();baseline_hu=[];baseline_dealin=[];baseline_loss=Counter();started=time.perf_counter()
    tasks=[(seed,model,max_steps,rules,baseline) for seed in seeds]
    if workers>1:
        # Windows spawn is supported because the task function lives at module scope.
        # map preserves seed order; a worker returns errors instead of losing a pair.
        with ProcessPoolExecutor(max_workers=workers) as pool:
            outcomes=list(pool.map(_evaluate_pair,tasks))
    else:outcomes=map(_evaluate_pair,tasks)
    for seed,a,b,error_text in outcomes:
        try:
            if error_text is not None:raise RuntimeError(error_text)
            delta=((a['scores'][0]-b['scores'][0])+(b['scores'][1]-a['scores'][1]))/2.
            records.append({'seed':seed,'valid':True,'delta':delta,'games':[a,b]})
            for game,seat,other in ((a,0,1),(b,1,0)):
                candidate_scores.append(game['scores'][seat]);baseline_scores.append(game['scores'][other])
                hu.append(game['hu'][seat]>0);dealin.append(game['dealin'][seat]>0);loss.update(game['loss_categories'][seat])
                baseline_hu.append(game['hu'][other]>0);baseline_dealin.append(game['dealin'][other]>0);baseline_loss.update(game['loss_categories'][other])
        except Exception as exc:
            error={'seed':seed,'error':str(exc)};errors.append(error);records.append({'seed':seed,'valid':False,'error':str(exc)})
        if len(records)%10==0:print(json.dumps({'evaluation_pairs':len(records),'errors':len(errors)}),flush=True)
    result=summarize_pairs(records)
    if baseline_revision(baseline)!=revision or baseline_source_tree_sha256(baseline)!=source_tree:errors.append({'error':'baseline source changed during evaluation'})
    def metrics(scores,wins,deals,losses):
        return {'complete_games':len(scores),'mean_net_score':statistics.mean(scores) if scores else None,
            'hu_rate':statistics.mean(wins) if wins else None,'dealin_rate':statistics.mean(deals) if deals else None,
            'negative_score_rate':statistics.mean(x<0 for x in scores) if scores else None,'gross_loss_by_ledger_reason':dict(losses)}
    result.update(schema_version=1, model_fingerprint=model_fingerprint(model),rules_fingerprint=fingerprint,
        baseline_kind='live_rules' if baseline=='live' else 'frozen_public_shape',baseline_revision=revision,
        candidate_kind='live_rules_with_rl' if baseline=='live' else 'standalone_ranker',
        baseline_source_tree_sha256=source_tree,workers=workers,
        baseline_time_budgeted=baseline=='live',
        train_seed_overlap=False,valid=not errors and len(records)==pairs,errors=errors,seeds=seeds,
        candidate=metrics(candidate_scores,hu,dealin,loss),baseline=metrics(baseline_scores,baseline_hu,baseline_dealin,baseline_loss),
        pairs=records,seconds=time.perf_counter()-started,
        promotion_note='No automatic approval. Requires independent rule certification, sufficient paired evidence and deployment gate.')
    stats=Counter()
    for pair in records:
        if pair['valid']:
            for game in pair['games']:stats.update(game.get('policy_stats',{}))
    result['candidate']['policy_stats']=dict(stats)
    result['candidate_policy_stats']=dict(stats)
    result['active_changes']=stats.get('changed',0)
    _write_json(output,result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    p=commands.add_parser('train');p.add_argument('--episodes',type=int,default=100);p.add_argument('--seed-start',type=int,default=0)
    p.add_argument('--output',default='artifacts/rl/candidate.json');p.add_argument('--resume');p.add_argument('--learning-rate',type=float,default=.03)
    p=commands.add_parser('train-live');p.add_argument('--episodes',type=int,default=100);p.add_argument('--seed-start',type=int,default=0)
    p.add_argument('--output',default='artifacts/rl-residual/candidate.json');p.add_argument('--resume');p.add_argument('--learning-rate',type=float,default=.03)
    p.add_argument('--batch-size',type=int,default=8);p.add_argument('--workers',type=int,default=4)
    p.add_argument('--objective',choices=('net_score','win_safety'),default='net_score')
    p=commands.add_parser('evaluate');p.add_argument('--model',required=True);p.add_argument('--pairs',type=int,default=100)
    p.add_argument('--baseline',choices=('shape','live'),default='shape')
    p.add_argument('--workers',type=int,default=1)
    p.add_argument('--seed-start',type=int,default=1000000);p.add_argument('--output',default='artifacts/rl/evaluation.json')
    for p in commands.choices.values():
        p.add_argument('--max-steps',type=int,default=2000);p.add_argument('--rules',help='RulesConfig JSON file')
    args=parser.parse_args();kwargs=vars(args);command=kwargs.pop('command');rules=kwargs.pop('rules')
    kwargs['rules']=json.loads(Path(rules).read_text(encoding='utf-8')) if rules else None
    if command=='evaluate':kwargs['model_path']=kwargs.pop('model')
    result={'train':train,'train-live':train_live,'evaluate':evaluate}[command](**kwargs)
    print(json.dumps(result['training']['last_run'] if command in ('train','train-live') else {k:v for k,v in result.items() if k not in ('pairs','seeds')},indent=2))
    if command in ('train','train-live') and result['training']['last_run']['errors'] or command=='evaluate' and not result['valid']:raise SystemExit(1)

if __name__=='__main__':main()

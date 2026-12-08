"""One complete offline learning cycle. Re-run to learn from fresh seeds.

Does not schedule itself or operate a real game. Immutable versioned artifacts
keep the currently active model intact while a new candidate is evaluated.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .policy import load_model
from .runner import train,train_live,evaluate
from .registry import promote

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--episodes',type=int,default=512);p.add_argument('--pairs',type=int,default=100)
    p.add_argument('--workers',type=int,default=2);p.add_argument('--seed-start',type=int)
    p.add_argument('--training',choices=('live','shape'),default='live')
    p.add_argument('--batch-size',type=int,default=8);p.add_argument('--learning-rate',type=float,default=.03)
    p.add_argument('--rules',help='RulesConfig JSON file used for both training and evaluation')
    p.add_argument('--eval-seed-start',type=int)
    p.add_argument('--output-dir',default='artifacts/rl');p.add_argument('--resume');p.add_argument('--profile')
    a=p.parse_args();root=Path(a.output_dir);root.mkdir(parents=True,exist_ok=True)
    previous=json.loads((root/'last_cycle.json').read_text(encoding='utf8')) if (root/'last_cycle.json').exists() else {}
    if not a.resume and previous:
        candidate=(root/previous['model_file']).resolve()
        if not candidate.is_relative_to(root.resolve()):raise ValueError('resume path escapes output directory')
        a.resume=str(candidate)
    try:old=load_model(a.resume) if a.resume else None
    except ValueError as exc:raise ValueError('incompatible resume model; use a new output directory') from exc
    if old and ((a.training=='live') != (old.get('policy_kind')=='rule_residual_v1')):
        raise ValueError('resume model is incompatible with selected training; use a new output directory')
    rules=json.loads(Path(a.rules).read_text(encoding='utf8')) if a.rules else None
    start=a.seed_start if a.seed_start is not None else max((old or {}).get('training',{}).get('train_seeds',[]),default=-1)+1
    model_name=f'candidate-{start}-{a.episodes}.json';mp=root/model_name
    if mp.exists():raise ValueError('candidate version exists; use fresh seed-start or explicit resume')
    kwargs=dict(episodes=a.episodes,seed_start=start,output=mp,resume=a.resume,learning_rate=a.learning_rate,rules=rules)
    model=train_live(**kwargs,batch_size=a.batch_size,workers=a.workers) if a.training=='live' else train(**kwargs)
    if model['training']['last_run']['errors']:raise RuntimeError('training games failed; candidate not evaluated')
    ep=root/f'evaluation-{model["fingerprint"][:16]}.json'
    last_eval_start=previous.get('evaluation_seed_end',999999)+1
    eval_start=a.eval_seed_start if a.eval_seed_start is not None else max(1000000,last_eval_start)
    if eval_start<last_eval_start:raise ValueError('cycle evaluation must use fresh held-out seeds')
    report=evaluate(model_path=mp,pairs=a.pairs,seed_start=eval_start,output=ep,baseline='live',workers=a.workers,rules=rules)
    result={'model':str(mp),'model_file':model_name,'evaluation':str(ep),'evaluation_file':ep.name,
            'evaluation_seed_end':eval_start+a.pairs-1,'registry_promoted':False,'activated':False}
    if not report['valid']:raise RuntimeError('evaluation invalid; no promotion')
    try:
        if not a.profile:raise ValueError('房间规则尚未认证，保留当前线上策略')
        profile_path=Path(a.profile)
        profile=json.loads(profile_path.read_text(encoding='utf8'))
        profile_bytes=json.dumps(profile,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
        profile_name=f'profile-{hashlib.sha256(profile_bytes).hexdigest()}.json'
        target=root/profile_name
        try:
            with target.open('xb') as file:file.write(profile_bytes)
        except FileExistsError:
            if target.read_bytes()!=profile_bytes:raise ValueError('existing content-addressed profile differs; refusing overwrite')
        promote(root,model_name,ep.name,profile_name)
        result['registry_promoted']=True
        from srv.rl_runtime import MODEL_DIR
        result['activated']=root.resolve()==MODEL_DIR.resolve()
    except (ValueError,OSError,KeyError,TypeError) as exc:
        result['reason']=str(exc)
    (root/'last_cycle.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()

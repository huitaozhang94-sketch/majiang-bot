"""Fail-closed artifact promotion. Room certification is external evidence,
not something training can grant itself. No pickle or executable model files.
"""
import hashlib
import json
import math
from pathlib import Path
import statistics
from .policy import load_model,has_decision_profile

MIN_PAIRS=100

def current_revision():
    from srv.license_server import _source_revision
    return _source_revision()

def _path(root,name):
    root=Path(root).resolve();path=(root/name).resolve()
    if not path.is_relative_to(root) or path==root or Path(name).is_absolute():
        raise ValueError('artifact path escapes registry')
    return path

def _read(path):
    if path.stat().st_size>20_000_000:raise ValueError('artifact too large')
    data=json.loads(path.read_text(encoding='utf8'))
    if not isinstance(data,dict):raise ValueError('invalid artifact')
    return data

def _sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_bundle(root,model_file,evaluation_file,profile_file,body=None,expected_revision=None):
    root=Path(root)
    mp,ep,pp=[_path(root,n) for n in (model_file,evaluation_file,profile_file)]
    model=load_model(mp);e=_read(ep);profile=_read(pp)
    if profile.get('certified') is not True or not profile.get('evidence'):
        raise ValueError('room rules are not certified')
    fp=model['rules_fingerprint']
    if profile.get('rules_fingerprint')!=fp or e.get('rules_fingerprint')!=fp:
        raise ValueError('rule fingerprints disagree')
    if e.get('model_fingerprint')!=model['fingerprint']:
        raise ValueError('evaluation belongs to another model')
    if e.get('baseline_kind')!='live_rules' or not e.get('baseline_revision'):
        raise ValueError('must compare against deployed rules baseline')
    if e.get('candidate_kind')!='live_rules_with_rl':
        raise ValueError('must evaluate the actual hybrid deployment policy')
    from .runner import baseline_source_tree_sha256
    if not e.get('baseline_source_tree_sha256'):
        raise ValueError('evaluation source hash missing')
    if e['baseline_source_tree_sha256']!=baseline_source_tree_sha256('live'):
        raise ValueError('evaluation source changed since evaluation')
    if expected_revision is not None and e['baseline_revision']!=expected_revision:
        raise ValueError('rules baseline changed since evaluation')
    if e.get('valid') is not True or e.get('errors')!=[] or e.get('train_seed_overlap') is not False:
        raise ValueError('invalid evaluation run')
    records=e.get('pairs') or [];seeds=e.get('seeds') or []
    if (not isinstance(records,list) or not isinstance(seeds,list)
            or any(not isinstance(p,dict) for p in records)
            or len(records)<MIN_PAIRS or any(type(s) is not int for s in seeds)
            or len(seeds)!=len(records) or len(set(seeds))!=len(seeds)
            or e.get('complete_pairs')!=len(records) or any(p.get('valid') is not True for p in records)
            or [p.get('seed') for p in records]!=seeds):
        raise ValueError('insufficient or incomplete independent pairs')
    if set(seeds)&set(model['training'].get('train_seeds',[])):
        raise ValueError('evaluation seed leakage')
    residual_counts={'ranked':0,'changed':0,'protected':0}
    profile_counts={'profile_compared':0,'profile_changed':0}
    for record in records:
        games=record.get('games')
        if not isinstance(games,list) or len(games)!=2:raise ValueError('missing completed paired games')
        for game in games:
            if not isinstance(game,dict) or game.get('terminal') is not True or game.get('seed')!=record['seed']:
                raise ValueError('incomplete paired game')
            scores=game.get('scores')
            if (not isinstance(scores,list) or len(scores)!=4
                    or any(type(x) not in (int,float) or not math.isfinite(x) for x in scores)
                    or abs(sum(scores))>1e-9):raise ValueError('invalid paired score ledger')
            if model.get('policy_kind')=='rule_residual_v1':
                stats=game.get('policy_stats')
                if (not isinstance(stats,dict)
                        or any(type(stats.get(k,0)) is not int or stats.get(k,0)<0 for k in residual_counts)
                        or stats.get('changed',0)>stats.get('ranked',0)):
                    raise ValueError('invalid residual action counters')
                for k in residual_counts:residual_counts[k]+=stats.get(k,0)
                if has_decision_profile(model):
                    if (any(type(stats.get(k,0)) is not int or stats.get(k,0)<0 for k in profile_counts)
                            or stats.get('profile_changed',0)>stats.get('profile_compared',0)):
                        raise ValueError('invalid profile action counters')
                    for k in profile_counts:profile_counts[k]+=stats.get(k,0)
        a,b=[g['scores'] for g in games]
        delta=((a[0]-b[0])+(b[1]-a[1]))/2
        if type(record.get('delta')) not in (int,float) or abs(record['delta']-delta)>1e-9:
            raise ValueError('paired difference mismatch')
    if model.get('policy_kind')=='rule_residual_v1':
        reported=e.get('candidate_policy_stats') or {}
        if (residual_counts['changed']+profile_counts['profile_changed']==0
                or any(reported.get(k,0)!=v for k,v in residual_counts.items())):
            raise ValueError('no verified residual action changes; timing noise is not learned improvement')
        if has_decision_profile(model) and any(reported.get(k,0)!=v for k,v in profile_counts.items()):
            raise ValueError('profile action counter mismatch')
    values=[p.get('delta') for p in records];ci=e.get('ci95')
    if (any(type(x) not in (int,float) or not math.isfinite(x) for x in values)
            or not isinstance(ci,list) or len(ci)!=2
            or any(type(x) not in (int,float) or not math.isfinite(x) for x in ci)):
        raise ValueError('nonfinite evaluation statistics')
    mean=statistics.mean(values)
    # Independent conservative normal interval in addition to reported paired
    # bootstrap. A single positive mean or an approval boolean is insufficient.
    lower=mean-1.96*statistics.stdev(values)/math.sqrt(len(values))
    reported_mean=e.get('mean_net_difference')
    if (type(reported_mean) not in (int,float) or not math.isfinite(reported_mean)
            or ci[0]<=0 or lower<=0 or ci[0]>ci[1] or abs(reported_mean-mean)>1e-9):
        raise ValueError('positive net-score improvement not established')
    match=profile.get('match')
    if not isinstance(match,dict) or set(match)!= {'ruleset','room','room_options','overrides'}:
        raise ValueError('missing exact room match')
    if body is not None:
        actual={'ruleset':body.get('ruleset'),'room':body.get('room'),
                'room_options':(body.get('state') or {}).get('room_options') or {},
                'overrides':body.get('overrides') or {}}
        if actual!=match:raise ValueError('live room does not match certified profile')
    return model

def promote(root,model_file,evaluation_file,profile_file):
    root=Path(root)
    validate_bundle(root,model_file,evaluation_file,profile_file,expected_revision=current_revision())
    manifest={'schema_version':1,'model_file':model_file,'evaluation_file':evaluation_file,'profile_file':profile_file}
    for key in ('model','evaluation','profile'):
        manifest[key+'_sha256']=_sha(_path(root,manifest[key+'_file']))
    target=root/'active.json'
    if target.exists():(root/'previous-active.json').write_bytes(target.read_bytes())
    temp=root/'active.json.tmp';temp.write_text(json.dumps(manifest,indent=2),encoding='utf8');temp.replace(target)
    return manifest

def load_active(root,body,expected_revision=None):
    root=Path(root);manifest=_read(root/'active.json')
    if manifest.get('schema_version')!=1:raise ValueError('unsupported manifest')
    for key in ('model','evaluation','profile'):
        if _sha(_path(root,manifest[key+'_file']))!=manifest.get(key+'_sha256'):
            raise ValueError('artifact changed after validation')
    return validate_bundle(root,manifest['model_file'],manifest['evaluation_file'],manifest['profile_file'],body,expected_revision)

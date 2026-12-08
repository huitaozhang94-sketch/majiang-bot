from collections import Counter
import importlib.util
import json
import os
from pathlib import Path
import pytest


def loader():
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-progress-policy/evaluate.py'
    spec=importlib.util.spec_from_file_location('progress_evaluation_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_new_fixed_policy_uses_disjoint_balanced_games_and_same_full_goal():
    m=loader();seen=set()
    for phase,n in [('control',16),('development',48),('heldout',128)]:
        rows=m.scheduled_games(phase);seeds={r['seed'] for r in rows};assert len(seeds)==n and not seeds&seen;seen|=seeds
        assert Counter((r['dealer'],r['relative_role']) for r in rows)==Counter({(d,r):n//16 for d in range(4) for r in range(4)})
    assert not seen & set(m.OLD.PROTOCOL['development']+m.OLD.PROTOCOL['heldout'])
    assert m.PROTOCOL['absolute_targets']=={'net_per29_gt':100,'hu_rate_min':.8,'dealin_rate_max':.3}
    assert m.PROTOCOL['fixed_strength']==1. and m.PROTOCOL['prior_policy_failed']


def test_progress_registration_binds_prior_failure_and_new_guard(tmp_path,monkeypatch):
    m=loader();target=tmp_path/'registered'
    if os.name=='nt':target=Path('\\\\?\\'+str(target))
    monkeypatch.setattr(m,'OUT',target);_,source=m.register()
    proof=json.loads((m.OUT/'source-manifest.json').read_text(encoding='utf8'))
    assert proof['source']==source
    assert {'training/progress_selector.py','training/native_progress_guard.py','training/event_selector.py'}<=set(proof['files'])
    assert proof['prior_final_sha256']==m.sha(m.OLD.OUT/'heldout-1.0.json')


def test_global_registry_rejects_overlap_even_with_different_experiment_key(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'REGISTRY',tmp_path)
    (tmp_path/'other.json').write_text(json.dumps({'source':'other','cohorts':{'heldout':[m.PROTOCOL['heldout'][0]]}}),encoding='utf8')
    with pytest.raises(ValueError,match='overlap'):m.reserve_cohorts('source')


def test_registry_transaction_blocks_interleaved_overlapping_experiments(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'REGISTRY',tmp_path)
    original_open=Path.open;attempted=[];success=[]
    def interleave(path,mode='r',*args,**kwargs):
        if mode=='x' and path.suffix=='.json' and not attempted:
            attempted.append(True);old=m.PROTOCOL
            m.PROTOCOL=dict(old,control=[s+100000 for s in old['control']])
            try:
                try:m.reserve_cohorts('second');success.append('second')
                except ValueError:pass
            finally:m.PROTOCOL=old
        return original_open(path,mode,*args,**kwargs)
    monkeypatch.setattr(Path,'open',interleave)
    m.reserve_cohorts('first');success.append('first')
    assert success==['first']


def test_final_is_claimed_once_with_fixed_complete_development(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path/'trial');m.OUT.mkdir();monkeypatch.setattr(m,'REGISTRY',tmp_path/'registry')
    rows=[]
    for item in m.scheduled_games('development'):
        a={'net_score':0,'scores':[0]*4,'hu':1,'dealin':0,'action_sha256':'a','initial_world_sha256':'world'}
        scores=[0]*4;scores[item['hero']]=1;scores[(item['hero']+1)%4]=-1
        b=dict(a,net_score=1,scores=scores,action_sha256='b')
        rows.append(dict(item,baseline=a,candidate=b,delta=1))
    record={'source':'source','phase':'development','valid':True,'rows':rows,'summary':m.summary(rows)}
    (m.OUT/'development.json').write_text(json.dumps(record),encoding='utf8')
    m.claim_heldout('source')
    with pytest.raises(ValueError):m.claim_heldout('source')

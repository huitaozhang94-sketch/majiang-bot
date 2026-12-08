"""Whole-policy tests must balance dealer-relative roles and preserve gates."""
from collections import Counter
import importlib.util
from pathlib import Path


def loader():
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-independent-native-targets/evaluate_joint.py'
    spec=importlib.util.spec_from_file_location('joint_policy_evaluation_test',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def test_policy_schedule_balances_all_dealer_relative_roles_before_outcomes():
    m=loader();cohorts=[]
    for phase,size in [('control',16),('development',48),('heldout',128)]:
        rows=m.scheduled_games(phase);assert len(rows)==size
        assert len({r['seed'] for r in rows})==size
        assert Counter((r['hero']-r['dealer'])%4 for r in rows)==Counter({i:size//4 for i in range(4)})
        assert Counter((r['dealer'],r['relative_role']) for r in rows)==Counter({(d,r):size//16 for d in range(4) for r in range(4)})
        cohorts.append({r['seed'] for r in rows})
    assert all(not a&b for i,a in enumerate(cohorts) for b in cohorts[i+1:])
    assert not set.union(*cohorts)&set(m.C.PROTOCOL['train']+m.C.PROTOCOL['calibration'])


def test_per29_profit_is_separate_from_validated_policy_improvement():
    m=loader();arm={'net_score':10,'hu':1,'dealin':0,'action_sha256':'same'}
    rows=[{'baseline':dict(arm),'candidate':dict(arm),'delta':0} for _ in range(16)]
    s=m.summary(rows)
    assert s['candidate']['net_per29']==290
    assert m.absolute_targets(s)
    assert not m.incremental_gate(s)  # Lucky unchanged control is not improvement.
    s['paired_net_ci95']=[1,3];s['paired_delta_mean']=2;s['changed_trajectories']=1
    assert m.incremental_gate(s)
    s['candidate']['hu_rate']=.99
    assert not m.incremental_gate(s)
    s['candidate']['hu_rate']=1;s['candidate']['dealin_rate']=.01
    assert not m.incremental_gate(s)


def test_evaluation_rejects_incomplete_cohort_instead_of_dropping_failures():
    import pytest
    m=loader();rows=m.scheduled_games('development')
    m.verify_schedule('development',rows)
    for invalid in [rows[:-1],rows+[rows[0]],list(reversed(rows)),[dict(r,hero=r['dealer']) for r in rows]]:
        with pytest.raises(ValueError):m.verify_schedule('development',invalid)


def test_final_holdout_is_claimed_once_across_all_strengths(tmp_path,monkeypatch):
    import json
    import pytest
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path)
    results=[]
    for weight,gain in [(.25,1),(.5,2),(1.,0)]:
        rows=[]
        for item in m.scheduled_games('development'):
            a={'net_score':0,'hu':1,'dealin':0,'action_sha256':'old'}
            b=dict(a,net_score=gain,action_sha256='new' if gain else 'old')
            rows.append(dict(item,baseline=a,candidate=b,delta=gain))
        record={'source':'fixed','phase':'development','weight':weight,'valid':True,'rows':rows,'summary':m.summary(rows)}
        (tmp_path/f'development-{weight}.json').write_text(json.dumps(record),encoding='utf8');results.append(record)
    selection=m.choose_development(results,'fixed')
    assert selection['weight']==.5
    wrong=dict(selection,weight=.25,development_sha256=m.sha(tmp_path/'development-0.25.json'))
    (tmp_path/'selection.json').write_text(json.dumps(wrong),encoding='utf8')
    with pytest.raises(ValueError,match='deterministic'):m.claim_heldout('fixed')
    (tmp_path/'selection.json').write_text(json.dumps(selection),encoding='utf8')
    assert m.claim_heldout('fixed')==selection
    with pytest.raises(ValueError):m.claim_heldout('fixed')


def test_other_strength_checkpoint_and_nonoptimal_selection_block_holdout(tmp_path,monkeypatch):
    import pytest
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path)
    (tmp_path/'heldout-0.25.checkpoint.json').write_text('[]',encoding='utf8')
    with pytest.raises(ValueError,match='heldout'):m.claim_heldout('fixed')

import importlib.util
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('_test_net_validation',ROOT/'diagnostics/20261117-recorded-profile/evaluate_net.py')
E=importlib.util.module_from_spec(s);s.loader.exec_module(E)


def test_fixed_cohorts_are_disjoint_balanced_and_fresh():
    a=E.schedule('control');b=E.schedule('heldout')
    assert len(a)==16 and len(b)==128
    assert not {r['seed'] for r in a}&{r['seed'] for r in b}
    assert not {r['seed'] for r in a+b}&set(E.T.C.PROTOCOL['train']+E.T.C.PROTOCOL['calibration'])
    assert len({(r['dealer'],r['relative_role']) for r in a})==16
    assert E.Counter((r['dealer'],r['relative_role']) for r in b)==E.Counter({(d,r):8 for d in range(4) for r in range(4)})


def test_final_business_goal_ignores_auxiliary_metrics_and_baseline_advantage():
    summary={'candidate':{'total_net':442,'hu_rate':.1,'dealin_rate':.9},'baseline':{'total_net':999},'paired_net_ci95':[-10.,1.]}
    assert E.goal_met(summary,128)
    summary['candidate']['total_net']=441
    assert not E.goal_met(summary,128)

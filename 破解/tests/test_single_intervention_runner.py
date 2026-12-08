import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('_test_single_runner',ROOT/'diagnostics/20261117-recorded-profile/evaluate_single_intervention.py')
R=importlib.util.module_from_spec(s);s.loader.exec_module(R)


def test_confirmed_episode_reset_is_used_by_the_actual_runner(monkeypatch):
    called=[];hero=R.Candidate.__new__(R.Candidate);hero.selector=SimpleNamespace(reset_history=lambda:called.append('reset'))
    monkeypatch.setattr(R,'base_episode',lambda *args:called.append('run'))
    R.E.B.episode(1,0,hero,object())
    assert called==['reset','run']
    called.clear();R.E.B.episode(1,0,object(),object())
    assert called==['run']


def test_new_fixed_queues_are_fresh_and_net_is_still_the_only_goal():
    assert R.E.PROTOCOL['control']==list(range(843000,843016))
    assert R.E.PROTOCOL['heldout']==list(range(844000,844128))
    assert R.E.goal_met({'candidate':{'total_net':442,'hu_rate':0.,'dealin_rate':1.},'paired_net_ci95':[-100.,0.]},128)

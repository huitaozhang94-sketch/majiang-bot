import importlib.util
from pathlib import Path

import pytest


def evaluator():
    path=Path('diagnostics/20261118-compact-discard-independent/evaluate_profit.py')
    assert path.exists(),'fresh fixed128 discard-only evaluation is missing'
    spec=importlib.util.spec_from_file_location('discard_fixed_independent_test',path)
    E=importlib.util.module_from_spec(spec);spec.loader.exec_module(E)
    return E


def test_development_selection_requires_complete32_net_gain_only():
    E=evaluator()
    summary=dict(baseline=dict(games=32,total_net=-8,hu_rate=1),improvement=dict(games=32,total_net=46,hu_rate=0))
    assert E.choose(summary)=='improvement'
    summary['improvement']['total_net']=-8
    with pytest.raises(ValueError):E.choose(summary)
    summary['improvement']['total_net']=46;summary['improvement']['games']=31
    with pytest.raises(ValueError):E.choose(summary)


def test_original_goal_is_strict_normalized29_above100_after_all128():
    E=evaluator()
    assert E.net_goal(441,128) is False
    assert E.net_goal(442,128) is True
    for n in (29,32,127,129):
        with pytest.raises(ValueError):E.net_goal(1000,n)

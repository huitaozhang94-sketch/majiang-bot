import importlib.util
from pathlib import Path

import pytest


def pipeline():
    path=Path(__file__).parents[1]/'diagnostics/20261118-incumbent-iteration/continue_pipeline.py'
    spec=importlib.util.spec_from_file_location('incumbent_pipeline_test',path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def test_reused_pid_or_changed_command_is_not_treated_as_the_same_collector():
    P=pipeline();expected=dict(pid=123,create_time=456.,cmdline=['python.exe','collect.py','collect'])
    assert P.same_process(expected,dict(expected))
    assert not P.same_process(expected,dict(expected,create_time=457.))
    assert not P.same_process(expected,dict(expected,cmdline=['python.exe','different.py']))


def test_missing_collector_is_not_success_without_complete_exact_cohort():
    P=pipeline();schedule=[11,12,21]
    with pytest.raises(ValueError):P.completed_collection(dict(phase='collecting',complete=2),['11.json','12.json'],schedule)
    with pytest.raises(ValueError):P.completed_collection(dict(phase='complete',complete=3),['11.json','12.json','22.json'],schedule)
    assert P.completed_collection(dict(phase='complete',complete=3),['11.json','12.json','21.json'],schedule)

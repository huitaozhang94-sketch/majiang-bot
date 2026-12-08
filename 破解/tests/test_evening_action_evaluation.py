import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def evaluation():
    path = Path(__file__).resolve().parents[1] / 'diagnostics/20261118-evening-action-unit/evaluate_models.py'
    spec = importlib.util.spec_from_file_location('evening_action_evaluation_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def observation():
    return {'state': {'stage': 'discard', 'is_my_turn': True, 'my_index': 0},
            'available': ['discard', 'gang']}


def policy(evaluation, monkeypatch, scores):
    def features(public, action):
        assert set(public) == {'state', 'available'}
        return [action['tile']]

    runtime = {'features': SimpleNamespace(features=features),
               'model': SimpleNamespace(predict_pool=lambda *a, **k: scores),
               'driver': SimpleNamespace(digest=lambda value: str(value))}
    monkeypatch.setattr(evaluation, 'initialize', lambda: runtime)
    return evaluation.CashPolicy(lambda public, legal: legal[0], {'test_model': True})


def test_complete_pool_compares_kong_to_every_discard(evaluation, monkeypatch):
    choices = [{'type': 'gang', 'kind': 'bu', 'tile': 1},
               {'type': 'discard', 'tile': 2}, {'type': 'discard', 'tile': 3}]
    chooser = policy(evaluation, monkeypatch, [0., 5., 2.])
    original = copy.deepcopy(choices)
    assert chooser(observation(), choices) == choices[1]
    assert choices == original
    assert chooser.decisions[0]['baseline_action'] == choices[0]
    assert chooser.decisions[0]['override'] is True
    assert chooser.decisions[0]['legal_actions'] == original


def test_no_selfdraw_decline_or_response_override(evaluation, monkeypatch):
    chooser = policy(evaluation, monkeypatch, [0., 99.])
    choices = [{'type': 'zimo'}, {'type': 'discard', 'tile': 3}]
    assert chooser(observation(), choices) == choices[0]
    public = observation()
    public['state']['stage'] = 'hu_response'
    choices = [{'type': 'hu'}, {'type': 'guo'}]
    assert chooser(public, choices) == choices[0]
    assert chooser.decisions == []


def test_ties_keep_baseline_and_every_new_turn_is_evaluated(evaluation, monkeypatch):
    chooser = policy(evaluation, monkeypatch, [0., 0.])
    choices = [{'type': 'discard', 'tile': 1}, {'type': 'discard', 'tile': 2}]
    for _ in range(3):
        assert chooser(observation(), choices) == choices[0]
    assert len(chooser.decisions) == 3
    assert not any(row['override'] for row in chooser.decisions)


def test_selection_uses_whole_game_net_only(evaluation):
    rows = [{'arms': {'l2-30': {'net_score': -2}, 'l2-300': {'net_score': 8}}},
            {'arms': {'l2-30': {'net_score': 15}, 'l2-300': {'net_score': 0}}}]
    assert evaluation.choose_model(rows) == 'l2-30'
    rows[1]['arms']['l2-30']['net_score'] = 10
    assert evaluation.choose_model(rows) == 'l2-30'


def test_source_snapshot_rejects_pilot_models(evaluation):
    with pytest.raises(ValueError, match='formal'):
        evaluation.check_fit_contract({'mode': 'pilot'}, {})

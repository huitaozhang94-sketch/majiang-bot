import copy
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from training import evening_action_tree as model


def fixture_rows():
    spec = importlib.util.spec_from_file_location('tree_test_paired_fixtures', Path(__file__).with_name('test_evening_action_model.py'))
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    return fixture.rows()


def test_raw_public_context_and_matching_baseline_survive_pair_adapter():
    rows = fixture_rows()
    x, baseline, target, weights, groups = model.paired_arrays(rows)
    assert np.array_equal(x, np.asarray([row['x'] for row in rows]))
    for indices in groups.values():
        anchor = next(i for i in indices if rows[i]['baseline'])
        assert all(np.array_equal(baseline[i], x[anchor]) for i in indices)
        assert target[anchor] == 0 and weights[anchor] == 0
    totals = [sum(w for r,w in zip(rows,weights) if r['hand_id']==hand) for hand in ['0','1','2','3']]
    assert totals == pytest.approx([totals[0]]*4)


def test_cash_offsets_do_not_change_the_action_preference():
    rows = fixture_rows()
    original = copy.deepcopy(rows)
    fitted = model.fit(rows, depth=2, min_leaf=1, iterations=8)
    shifted = copy.deepcopy(rows)
    for r in shifted: r['world_cash'] = [value+2000+j for j,value in enumerate(r['world_cash'])]
    vectors = [r['x'] for r in rows[:2]]
    score = model.predict_pool(fitted, vectors, baseline_index=1)
    assert score[0] > 0 and score[1] == 0
    assert model.predict_pool(model.fit(shifted, depth=2, min_leaf=1, iterations=8), vectors, baseline_index=1) == score
    assert rows == original and fitted['production_enabled'] is False


def test_root_metrics_include_complete_hands_with_no_eligible_root():
    rows = fixture_rows()
    fitted = model.fit(rows, min_leaf=1)
    a = model.metrics(rows, fitted, hand_ids=['0','1','2','3'])
    b = model.metrics(rows, fitted, hand_ids=['0','1','2','3','empty'])
    assert b['complete_hands'] == 5
    assert b['mean_root_cash_delta'] == pytest.approx(a['mean_root_cash_delta']*4/5)
    with pytest.raises(ValueError): model.metrics(rows, fitted, hand_ids=['0','1','2'])


@pytest.mark.parametrize('mutation',['pool','worlds','incomplete','range'])
def test_invalid_paired_terminal_rows_are_rejected(mutation):
    rows = fixture_rows()
    if mutation == 'pool': rows.pop(0)
    if mutation == 'worlds': rows[0]['world_ids'].reverse()
    if mutation == 'incomplete': rows[0]['terminal_complete'] = False
    if mutation == 'range': rows[0]['x'][1] = 1.1
    with pytest.raises(ValueError): model.fit(rows)


@pytest.mark.parametrize('key',['room_rules_sha256','scoring_version','feature_version','public_feature_names'])
def test_wrong_rules_and_public_feature_contracts_are_rejected(key):
    rows = fixture_rows()
    fitted = model.fit(rows, min_leaf=1)
    fitted[key] = 'wrong'
    with pytest.raises(ValueError): model.predict_pool(fitted,[r['x'] for r in rows[:2]],baseline_index=1)

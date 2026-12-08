"""Catch inventory repairs, future leakage, and root/episode split leakage."""
import copy
from pathlib import Path

import pytest

from training import real_case_curriculum as C
from training.rules import ProfitRulesConfig


DATA = Path(__file__).resolve().parents[1] / 'diagnostics/20261114-all-friend'


@pytest.fixture(scope='module')
def cases():
    return C.load_cases(DATA)


def get(cases, case_id):
    return next(c for c in cases if c['case_id'] == case_id)


def test_loader_includes_all_public_cases_but_only_metadata_from_audit(cases):
    assert len(cases) == 1264
    assert len({c['case_id'] for c in cases}) == 1264
    assert sum('legal_hu_choice' in c['tags'] for c in cases) == 14
    assert set(c['split'] for c in cases) == {'train', 'validation', 'test'}
    for hand in {c['hand_id'] for c in cases}:
        assert len({c['split'] for c in cases if c['hand_id'] == hand}) == 1
    for group in {c['group_id'] for c in cases}:
        assert len({c['split'] for c in cases if c['group_id'] == group}) == 1
    assert all('observed_net_raw' not in c for c in cases)


@pytest.mark.parametrize('case_id', [
    '62a619818695b8955732', 'f1367fe30b8d591b9c63', '876cfa6694d614a70371'])
def test_real_selfdraw_roots_preserve_public_state_and_108_tiles(cases, case_id):
    c = get(cases, case_id)
    env, hero, meta = C.sample_root(c, 710, ProfitRulesConfig())
    assert env.assert_invariants()
    assert env.current_player == hero == c['observation']['my_index']
    assert env.drawn and env.stage == 'discard'
    assert {'type': 'zimo'} in env.legal_actions()
    assert len(env.wall) == c['observation']['remaining_tiles']
    assert env.observe()['state']['hand'] == sorted(c['observation']['hand'], key=lambda t: (t['suit'], t['rank']))
    assert meta['historical_counterfactual_verified'] is False
    # Public winners necessarily cleared their declared lack suit. Their
    # remaining winning shape is still an explicitly unconditioned prior.
    for p in c['observation'].get('won_players',[]):
        assert all(t//9!=env.dingque[p] for t in env.hands[p])
        assert p in [e['seat'] for e in meta['public_clearance_evidence']]
    if not c['observation'].get('won_players'):
        assert meta['unknown_assignment'] == 'uniform_without_replacement'


def test_unknown_ron_tile_is_rejected_instead_of_guessing_river_tail(cases):
    c = get(cases, '39382d34c5f72003d164')
    with pytest.raises(C.RootRejected, match='missing_pending_tile'):
        C.sample_root(c, 1, ProfitRulesConfig())


def test_conservation_mismatch_is_rejected_instead_of_adjusting_wall(cases):
    c = copy.deepcopy(get(cases, 'f1367fe30b8d591b9c63'))
    c['observation']['remaining_tiles'] -= 1
    with pytest.raises(C.RootRejected, match='wall_count_mismatch'):
        C.sample_root(c, 1, ProfitRulesConfig())


def test_public_root_and_sampling_ignore_injected_future_and_historical_actions(cases):
    c = get(cases, 'f1367fe30b8d591b9c63')
    changed = copy.deepcopy(c)
    changed.update(outcome={'net': 9999}, observed_action='pass', tags=['manual_route'])
    changed['observation'].update(hands=[[4] * 13] * 4, wall=[4] * 55,
                                  future_draws=[4], historical_final_score=9999)
    a, _, ma = C.sample_root(c, 22, ProfitRulesConfig())
    b, _, mb = C.sample_root(changed, 22, ProfitRulesConfig())
    assert a.hands == b.hands and a.wall == b.wall
    assert a.observe() == b.observe()
    assert ma['public_sha256'] == mb['public_sha256']
    other, _, _ = C.sample_root(c, 23, ProfitRulesConfig())
    assert (a.hands, a.wall) != (other.hands, other.wall)


def test_coverage_reports_actual_root_refusals_and_empty_heldout_hu(cases):
    report = C.coverage(cases, rules=ProfitRulesConfig())
    assert report['total_cases'] == 1264
    hu = report['legal_hu']
    assert hu['total'] == 14 and hu['accepted'] == 3
    assert hu['rejected_reasons']['missing_pending_tile'] == 10
    assert hu['by_split']['validation']['accepted'] == 0
    assert hu['by_split']['test']['accepted'] == 0
    assert report['used_future_outcomes_as_input'] is False


def test_real_root_runs_to_terminal_with_recorded_public_win_choice(cases):
    from training import profit_policy as P
    c = get(cases, 'f1367fe30b8d591b9c63')
    model = P.new_model(ProfitRulesConfig())
    game, records = C.play_root(model, c, 800, training=False, root_choice='accept')
    assert game['terminal'] and sum(game['scores']) == 0
    assert game['hu'][game['candidate_seat']] == 1
    assert game['root_action']['type'] == 'zimo'
    assert records and game['policy_stats']['win_offers'] >= 1
    assert game['root_metadata']['split'] == 'train'
    assert game['historical_counterfactual_verified'] is False


def test_rejects_eval_roots_from_training_and_does_not_update_inplace(cases):
    from training import profit_policy as P
    model = P.new_model(ProfitRulesConfig())
    c = copy.deepcopy(get(cases, 'f1367fe30b8d591b9c63'))
    c['split'] = 'test'
    with pytest.raises(ValueError, match='heldout'):
        C.play_root(model, c, 1, training=True)
    c['split'] = 'train'
    with pytest.raises(ValueError, match='forced.*training'):
        C.play_root(model, c, 1, training=True, root_choice='decline')


def test_on_policy_root_training_updates_copy_and_journals_distinct_curriculum(cases, tmp_path):
    from training import profit_policy as P
    model = P.new_model(ProfitRulesConfig())
    original = P.fingerprint(model)
    rows = [get(cases, 'f1367fe30b8d591b9c63')]
    trained = C.train_roots(model, rows, episodes=2, batch_size=2, seed_start=72000,
                            output=tmp_path / 'curriculum.json')
    assert P.fingerprint(model) == original
    assert P.fingerprint(trained) != original
    curriculum = trained['training']['real_case_curriculum']
    assert curriculum['accepted_continuations'] == 2
    assert curriculum['historical_counterfactual_verified'] is False
    assert curriculum['root_ids'] == ['f1367fe30b8d591b9c63']
    assert trained['training']['episodes'] == 0  # full random games retain their separate count
    assert P.load_model(tmp_path / 'curriculum.json')['training']['real_case_curriculum'] == curriculum
    assert (tmp_path / 'curriculum.games.jsonl').is_file()


def test_explicit_incoming_tile_already_in_river_is_not_duplicated(cases):
    c = copy.deepcopy(get(cases, 'f1367fe30b8d591b9c63'))
    s = c['observation']; drawn = s['drawn_tile']
    s['hand'].remove(drawn); s['drawn_tile'] = None; s['is_my_turn'] = False
    s['pending_tile'] = drawn; s['pending_source'] = 0
    s['discards']['0'].append(drawn); s['river'].append(drawn)
    env, hero, _ = C.sample_root(c, 33, ProfitRulesConfig())
    assert env.assert_invariants() and env.pending['source'] == 0
    assert len(env.hands[hero]) == 13 and env.discards[0][-1] == 16
    assert env.legal_actions() == [{'type': 'hu'}, {'type': 'guo'}]
    env.step({'type': 'hu'})
    assert env.assert_invariants() and hero in env.winners
    del s['pending_source']
    with pytest.raises(C.RootRejected, match='missing_pending_source'):
        C.sample_root(c, 33, ProfitRulesConfig())


def test_all_root_training_can_include_exact_public_discard_states(cases):
    from training import profit_policy as P
    c = copy.deepcopy(get(cases, 'f1367fe30b8d591b9c63'))
    c['available'] = ['discard']; c['tags'] = []
    with pytest.raises(ValueError, match='no accepted training'):
        C.train_roots(P.new_model(ProfitRulesConfig()), [c], episodes=1)
    model = C.train_roots(P.new_model(ProfitRulesConfig()), [c], episodes=1,
                          seed_start=73000, root_scope='all')
    assert model['training']['real_case_curriculum']['root_scope'] == 'all'


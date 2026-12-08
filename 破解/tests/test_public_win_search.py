import copy
import pytest
from training import real_case_curriculum as C
from training.rules import ProfitRulesConfig


@pytest.fixture(scope='module')
def zimo_case():
    return next(c for c in C.load_cases() if c['case_id']=='f1367fe30b8d591b9c63')


def test_explicit_draw_phase_needs_no_invented_drawn_tile_and_conflict_refuses(zimo_case):
    c=copy.deepcopy(zimo_case);c['observation'].pop('drawn_tile',None)
    c['observation']['has_drawn']=True
    env,_,_=C.sample_root(c,81200,ProfitRulesConfig())
    assert env.drawn and {'type':'zimo'} in env.legal_actions()
    bad=copy.deepcopy(zimo_case);bad['observation']['has_drawn']=False
    with pytest.raises(C.RootRejected,match='conflicting_draw_phase'):
        C.sample_root(bad,81200,ProfitRulesConfig())


def test_only_public_case_fields_affect_worlds_and_paired_search(zimo_case):
    from training import public_win_search as S
    changed=copy.deepcopy(zimo_case)
    changed['observation'].update(hands=[[8]*13]*4,wall=[8]*55,future_draws=[8],outcome=999999)
    plain=S.search(zimo_case,worlds=2,world_seed_start=81200,rollout_seed_start=91200)
    injected=S.search(changed,worlds=2,world_seed_start=81200,rollout_seed_start=91200)
    assert plain['valid'] and plain['samples']==injected['samples']
    assert plain['public_sha256']==injected['public_sha256']
    assert plain['counts']['public_roots']==1 and plain['counts']['historical_hands']==1
    assert plain['counts']['hidden_worlds']==2 and plain['counts']['terminal_branches']==6
    assert plain['counts']['diagnostic_terminal_branches']==2
    assert plain['baseline_time_budgeted'] is True
    assert plain['execution_sensitivity']['paired_worlds_repeated_in_reverse_order']==1
    assert plain['real_game_calibrated'] is False
    assert plain['next_step']=='comparison_data_only_no_production_integration'
    for row in plain['samples']:
        assert row['accept']['terminal'] and row['decline']['terminal']
        assert row['accept']['initial_world_fingerprint']==row['decline']['initial_world_fingerprint']
        assert row['accept']['rollout_seed']==row['decline']['rollout_seed']
        assert row['decline']['first_action']['type']=='discard'
        assert row['accept']['net_score']-row['decline']['net_score']==row['accept_minus_decline']['net_score']
    assert plain['decline_executor']['root_rule']=='fixed_public_discard_only'
    assert 'kong' in plain['decline_executor']['omitted_root_actions']


def test_verified_history_is_gated_per_seat_without_promoting_other_seats(zimo_case):
    c=copy.deepcopy(zimo_case);hero=c['observation']['my_index']
    eligible=[p for p in range(4) if p!=hero and any(C._tile(t)//9!=C._seat(c['observation']['dingque_suits'],p)
                for t in C._seat(c['observation']['discards'],p,[]))]
    assert len(eligible)>=2
    c['observation']['discard_history_verified_seats']=[eligible[0]]
    env,_,meta=C.sample_root(c,84300,ProfitRulesConfig())
    history_evidence=[e['seat'] for e in meta['public_clearance_evidence'] if 'non_lack_discard' in e]
    assert history_evidence==[eligible[0]]
    assert all(t//9!=env.dingque[eligible[0]] for t in env.hands[eligible[0]])
    c['observation']['discard_history_verified_seats']=[4]
    with pytest.raises(C.RootRejected,match='invalid_verified_history_seats'):
        C.sample_root(c,84300,ProfitRulesConfig())


def test_refuses_missing_pending_or_unknown_pass_history_instead_of_repair(zimo_case):
    from training import public_win_search as S
    missing=copy.deepcopy(zimo_case);missing['observation'].update(is_my_turn=False)
    missing['available']=['hu','guo']
    report=S.search(missing,worlds=2,world_seed_start=81200,rollout_seed_start=91200)
    assert not report['valid'] and report['rejections'][0]['reason']=='missing_pending_tile'
    report=S.search(zimo_case,worlds=2,world_seed_start=81200,rollout_seed_start=91200,
                    rules=ProfitRulesConfig(passed_win='higher_until_draw'))
    assert not report['valid'] and report['rejections'][0]['reason']=='unknown_historical_pass_locks'
    with pytest.raises(ValueError,match='disjoint'):
        S.search(zimo_case,worlds=2,world_seed_start=81200,rollout_seed_start=81200)


def test_trusted_non_lack_history_forbids_lack_tiles_in_stable_opponent_hands(zimo_case):
    c=copy.deepcopy(zimo_case);c['observation']['discard_history_current_hand_verified']=True
    conditioned=[]
    for seed in range(24):
        env,hero,meta=C.sample_root(c,84200+seed,ProfitRulesConfig())
        for p in range(4):
            if p==hero:continue
            dq=C._seat(c['observation']['dingque_suits'],p)
            if any(C._tile(t)//9!=dq for t in C._seat(c['observation']['discards'],p,[])):
                conditioned.append(p)
                assert all(t//9!=dq for t in env.hands[p]),'known cleared opponent received lack suit'
                assert p in [row['seat'] for row in meta['public_clearance_evidence']]
        env.assert_invariants()
    assert conditioned


def test_conditioned_sampler_uses_completion_counts_instead_of_sequential_greedy():
    import random
    counts=[0,0,0]
    for seed in range(3800):
        hands,left=C.sample_conditioned_unknown([0,1,9,10,18,19],{1:2,2:2},{1:2,2:1},random.Random(seed))
        assert len(hands[1])==len(hands[2])==2 and len(left)==2
        assert all(t//9!=2 for t in hands[1]) and all(t//9!=1 for t in hands[2])
        counts[sum(t//9==0 for t in hands[1])]+=1
    # Independently counted completions: weights6,12,1, not1,4,1.
    assert counts[0]/3800==pytest.approx(6/19,abs=.025)
    assert counts[1]/3800==pytest.approx(12/19,abs=.025)
    assert counts[2]/3800==pytest.approx(1/19,abs=.015)
    with pytest.raises(C.RootRejected,match='clearance_assignment_infeasible'):
        C.sample_conditioned_unknown([18,19],{1:2},{1:2},random.Random(1))


def test_tiny_all_zero_or_all_one_events_do_not_report_certain_probabilities():
    from training import public_win_search as S
    zero=S._estimate([0]*4,1,kind='event')
    one=S._estimate([1]*4,1,kind='event')
    assert zero['ci95'][1]>.48 and zero['ci95'][0]==0
    assert one['ci95'][0]<.52 and one['ci95'][1]==1
    paired=S._estimate([0]*4,1,kind='paired_event')
    assert paired['ci95']==[-1.,1.]
    net=S._estimate([7]*4,1)
    assert net['ci95'] is None and net['exploratory_bootstrap_ci95']==[7,7]


def test_source_signature_includes_menu_and_ignores_unverified_gate_injection(zimo_case):
    from training import public_win_search as S
    case=copy.deepcopy(zimo_case);source=C.public_input_sha(case)
    case['observation']['discard_history_verified_seats']=[0]
    assert C.public_input_sha(case)==source
    assert C.public_input_sha(case,include_verification=True)!=source
    case['available']=['discard']
    assert C.public_input_sha(case)!=source
    bad=copy.deepcopy(zimo_case);bad['observation']['root_context']={'gang_shang':'hua'}
    report=S.search(bad,worlds=1,world_seed_start=81200,rollout_seed_start=91200)
    assert not report['valid'] and report['rejections'][0]['reason']=='unsupported_root_win_context'


def test_inconsistent_public_win_offer_refuses_unreconstructed_bonus_context(zimo_case):
    from training import public_win_search as S
    c=copy.deepcopy(zimo_case)
    c['observation']['win_offer']={'kind':'zimo','payment_per_payer':999,'payers':3,'total_income':2997}
    report=S.search(c,worlds=1,world_seed_start=81200,rollout_seed_start=91200,diagnostic_worlds=0)
    assert not report['valid'] and report['rejections'][0]['reason']=='public_win_offer_context_mismatch'


def test_actual_catalog_binds_source_before_conditioned_search(zimo_case):
    from pathlib import Path
    from training import public_win_search as S
    catalog=Path(__file__).resolve().parents[1]/'diagnostics/20261114-real-case/discard-provenance-v1/discard_history_current_hand_verified.json'
    r=S.search(zimo_case,worlds=1,world_seed_start=81200,rollout_seed_start=91200,
               diagnostic_worlds=0,clearance_catalog=catalog)
    assert r['valid'],r['rejections']
    assert r['provenance_binding']['case_id']==zimo_case['case_id']
    assert r['source_public_sha256']==C.public_input_sha(zimo_case)
    assert r['conditioned_public_sha256']==r['sampler_metadata']['public_sha256']==r['public_sha256']
    assert r['sampler_metadata']['discard_history_current_hand_verified'] is False
    assert r['sampler_metadata']['discard_history_verified_seats']==r['provenance_binding']['verified_seats']

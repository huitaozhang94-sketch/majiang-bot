import copy
import pytest
from training import real_case_curriculum as C


@pytest.fixture(scope='module')
def discard_case():
    return next(c for c in C.load_cases() if c['case_id']=='ed842ee861bade6b0bb6')


def test_discard_comparison_pairs_same_public_world_without_hidden_injection(discard_case):
    from training import public_discard_search as D
    case=copy.deepcopy(discard_case)
    codes=sorted(set(C._tile(t) for t in case['observation']['hand']))[:2]
    a=D.search(case,candidates=codes,worlds=2,world_seed_start=86000,rollout_seed_start=96000)
    case['observation'].update(wall=[8]*50,hands=[[8]*13]*4,outcome=999)
    b=D.search(case,candidates=codes,worlds=2,world_seed_start=86000,rollout_seed_start=96000)
    assert a['valid'] and b['valid']
    # Future time-budgeted rule searches may vary with load. Privacy binds the
    # actual sampled world and root action, without promising identical futures.
    for original,injected in zip(a['samples'],b['samples']):
        assert original['actions'].keys()==injected['actions'].keys()
        for code in original['actions']:
            assert original['actions'][code]['initial_world_fingerprint']==injected['actions'][code]['initial_world_fingerprint']
            assert original['actions'][code]['first_action']==injected['actions'][code]['first_action']
    assert a['public_sha256']==b['public_sha256']
    assert a['recommendation'] is None and not a['real_game_calibrated']
    # Both proposed alternatives and the independent rule baseline run in
    # each sampled world; the baseline is not one of these two low codes.
    assert a['counts']['terminal_branches']==6
    for world in a['samples']:
        outcomes=world['actions']
        assert len({x['initial_world_fingerprint'] for x in outcomes.values()})==1
        assert all(x['terminal'] for x in outcomes.values())


def test_real_catalog_clearance_gate_reaches_the_sampler(discard_case):
    from training import public_discard_search as D
    from pathlib import Path
    catalog=Path(__file__).resolve().parents[1]/'diagnostics/20261114-real-case/discard-provenance-v1/discard_history_current_hand_verified.json'
    code=C._tile(discard_case['observation']['hand'][0])
    report=D.search(discard_case,candidates=[code],worlds=1,catalog=catalog)
    assert report['valid'],report['rejections']
    assert report['provenance_gate']['verified_seats']
    assert report['provenance_gate']['global_bool_promoted'] is False
    proven={x['seat'] for x in report['sampler_metadata']['public_clearance_evidence']}
    assert set(report['provenance_gate']['verified_seats'])<=proven


def test_illegal_or_duplicate_candidates_never_generate_training_labels(discard_case):
    from training import public_discard_search as D
    missing=next(t for t in range(27) if t not in [C._tile(x) for x in discard_case['observation']['hand']])
    report=D.search(discard_case,candidates=[missing],worlds=1)
    assert not report['valid'] and not report['samples']
    assert report['rejections'][0]['reason']=='illegal_public_candidate'
    code=C._tile(discard_case['observation']['hand'][0])
    with pytest.raises(ValueError,match='unique'):
        D.search(discard_case,candidates=[code,code])


def test_complete_win_shape_with_unknown_draw_phase_cannot_be_labelled_nonwin():
    from training import public_discard_search as D
    case=copy.deepcopy(next(c for c in C.load_cases() if c['case_id']=='f1367fe30b8d591b9c63'))
    case['available']=['discard']
    case['observation'].pop('drawn_tile',None)
    case['observation'].pop('has_drawn',None)
    code=C._tile(case['observation']['hand'][0])
    report=D.search(case,candidates=[code],worlds=1)
    assert not report['valid'] and not report['samples']
    assert report['rejections'][0]['reason']=='unknown_draw_phase_for_complete_hand'

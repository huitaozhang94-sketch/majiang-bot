import json
from pathlib import Path
from training.payout_labels import public_observation
from test_full_action_targets import physical_root


def test_learned_pass_cannot_cancel_native_peng_clearing_last_lack():
    from training.native_progress_guard import veto
    env=physical_root([0,2,4,9,11,11,14,14,15,16,17,17,18],stage='meld_response',offered=11)
    obs=public_observation(env)
    r=veto(obs,{'type':'peng','tile':11},{'type':'guo'})
    assert r['veto'] and r['reason']=='native_peng_clears_last_lack'


def test_near_seven_pairs_remains_an_explicit_exception():
    from training.native_progress_guard import veto
    env=physical_root([0,0,2,2,4,4,9,9,11,11,13,15,18],stage='meld_response',offered=0)
    r=veto(public_observation(env),{'type':'peng','tile':0},{'type':'guo'})
    assert not r['veto'] and r['reason']=='near_seven_pairs_requires_value_comparison'


def test_no_blanket_peng_requirement_and_failed_projection_retains_native():
    from training.native_progress_guard import veto
    env=physical_root([0,2,4,9,11,11,14,14,15,16,17,18,19],stage='meld_response',offered=11)
    # Two lack tiles: Peng cannot finish clearing in its one forced discard.
    r=veto(public_observation(env),{'type':'peng','tile':11},{'type':'guo'})
    assert r['reason']!='native_peng_clears_last_lack'
    assert not veto({}, {'type':'guo'},{'type':'guo'})['veto']
    assert veto({}, {'type':'peng','tile':11},{'type':'guo'})['veto']


def test_all_exposed_counterexamples_use_public_states_only():
    from training.native_progress_guard import veto
    folder=Path(__file__).resolve().parents[1]/'diagnostics/20261117-event-policy/failed-policy-replays-v1'
    for seed in (772013,772123):
        case=json.loads((folder/f'{seed}.json').read_text(encoding='utf8'));f=case['changed_public_frames'][0]
        obs={'room':'178644','state':f['public_state'],'available':sorted({a['type'] for a in f['pool']})}
        r=veto(obs,f['baseline'],f['candidate'])
        assert r['veto']
    # The existing broad wait on this case must not be vetoed by those rules.
    case=json.loads((folder/'772127.json').read_text(encoding='utf8'));f=case['changed_public_frames'][0]
    obs={'room':'178644','state':f['public_state'],'available':sorted({a['type'] for a in f['pool']})}
    assert not veto(obs,f['baseline'],f['candidate'])['veto']

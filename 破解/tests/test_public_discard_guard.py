"""Public-only baseline-relative safety constraints for automatic Q reranking."""
import copy
import json
from pathlib import Path
import pytest
from training import public_discard_guard as G


def action(tile):return {'type':'discard','tile':tile}
def option(tile,xt,outs):return {'tile':tile,'shanten':xt,'ukeire':outs}


def test_filters_shanten_increase_and_dead_wait_but_allows_live_wait_change():
    opts=[option(0,0,8),option(1,1,30),option(2,0,0),option(3,0,2)]
    allowed,audit=G.guard_candidates(action(0),[action(t) for t in range(4)],[action(t) for t in range(4)],opts)
    assert allowed==[action(0),action(3)]
    assert {r['tile'] for r in audit['blocked']}=={1,2}
    assert audit['baseline_live_ready'] is True


def test_nonready_baseline_allows_improvement_and_same_shanten_without_outs_threshold():
    opts=[option(0,2,25),option(1,1,3),option(2,2,1),option(3,3,40)]
    allowed,_=G.guard_candidates(action(0),[action(3),action(2),action(1)],[action(t) for t in range(4)],opts)
    assert allowed==[action(0),action(2),action(1)]


@pytest.mark.parametrize('bad',[{'type':'gang','tile':1},action(4),{'type':'discard','tile':True}])
def test_rejects_illegal_or_non_discard_candidate(bad):
    with pytest.raises(ValueError):G.guard_candidates(action(0),[bad],[action(0),action(1)],[option(0,0,2),option(1,0,1)])


def test_baseline_always_retained_without_mutating_inputs_or_reading_other_fields():
    opts=[option(0,0,2),option(1,0,1)];before=copy.deepcopy(opts)
    expected=G.guard_candidates(action(0),[action(1)],[action(0),action(1)],opts)
    changed=copy.deepcopy(opts)
    for o in changed:o.update(future_net=99999,opponent_hands=[[1]*13]*4,wall=[1]*50)
    assert G.guard_candidates(action(0),[action(1)],[action(0),action(1)],changed)==expected
    assert opts==before and expected[0][0]==action(0)


def test_missing_duplicate_or_nonfinite_public_option_is_rejected():
    for opts in ([option(1,0,2)],[option(0,0,2),option(0,0,2)],[option(0,float('nan'),2)]):
        with pytest.raises(ValueError):G.guard_candidates(action(0),[action(0)],[action(0)],opts)


def test_all_observed_regressions_block_but_same_progress_live_swaps_remain_possible():
    root=Path(__file__).resolve().parents[1]
    rows=[json.loads(s) for s in (root/'artifacts/rl/public-discard-q/v1/full-game-falsification-2000600/action-diagnostics-replay-v1/matched-public-comparisons.jsonl').read_text('utf8').splitlines()]
    blocked_actual=0;live_swaps_allowed=0
    for row in rows:
        d=row['diagnostic'];opts=list(d['declared_public_options'].values());declared=[action(t) for t in row['candidates']]
        allowed,_=G.guard_candidates(row['baseline'],declared,declared,opts)
        blocked_actual+=row['chosen'] not in allowed
        if d['tags']['still_ready_but_loses_at_least_half_wait_copies']:
            assert row['chosen'] in allowed;live_swaps_allowed+=1
    assert len(rows)==964 and blocked_actual==234
    assert live_swaps_allowed==15

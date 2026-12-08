import copy
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
from live_advice import ready_review


def setup_ready(monkeypatch):
    hand = list(range(14))
    state = dict(hand=[C.V.tile(c) for c in hand], my_index=0, is_my_turn=True,
                 dingque_suit=2, dingque_suits={'0':2, '1':2, '2':1, '3':2},
                 remaining_tiles=12, melds=[], river=[], opponent_melds={},
                 won_players=[3], discards={})
    body = dict(ruleset='sichuan', state=state, available=['discard'])
    base = C._discard_resp(13, hand, 0, state=state)
    sources = {c: (.005, .003) for c in range(27)}
    sources[10] = (.04, .03)
    sources[13] = (.05, .02)
    monkeypatch.setattr(C.S, 'loss_pressure', lambda s, me, choices, p: (dict.fromkeys(choices, .2), {}))
    return body, base, Counter(hand), sources


def test_ready_restart_keeps_visible_inventory_and_rebuilds_selected_waits(monkeypatch):
    body, base, stock, sources = setup_ready(monkeypatch)
    original = copy.deepcopy((body, base))
    out = ready_review.choose(dict(body, disable_risk_penalty=True), base, C, stock, sources)
    review = out['analysis']['ready_comparison']
    assert review['changed'] and out['tile_label'] == C.label_of(9)
    assert review['selected'] == out['tile_label']
    assert set(out['analysis']['waits']) == {C.label_of(10), C.label_of(13)}
    assert out['analysis']['wait_inventory']['total_unseen'] == 6
    assert (body, base) == original


def test_risk_manual_plans_and_current_win_protect_action(monkeypatch):
    body, base, stock, sources = setup_ready(monkeypatch)
    monkeypatch.setattr(C.S, 'loss_pressure', lambda s, me, choices, p:
                        ({c: float(c != 13) for c in choices}, {}))
    assert not ready_review.choose(body, base, C, stock, sources)['analysis']['ready_comparison']['changed']
    for extra in ({'available':['discard','hu']}, {'manual_plan':{'mode':'flush','suit':0}}):
        assert ready_review.choose(dict(body, **extra), base, C, stock, sources) is base
    for prior in ({'river_horizon':{'complete':True}}, {'own_turn_cash_status':{'status':'active'}}):
        protected = dict(base, analysis=dict(base['analysis'], **prior))
        assert ready_review.choose(body, protected, C, stock, sources) is protected


def test_unknown_wall_retains_each_original_wait_and_its_payout(monkeypatch):
    body, base, stock, _ = setup_ready(monkeypatch)
    hand = C.hand_from_state(body['state'])
    # Discarding 4-dots only waits for 5-dots. Discarding 1-dot waits for both 2 and 5.
    base = C._discard_resp(12, hand, 0, state=body['state'])
    report = ready_review.choose(body, base, C, stock, None)['analysis']['ready_comparison']
    assert report['changed'] and report['selected'] == C.label_of(9)
    assert not report['source_estimates']
    assert 'draw_access' not in report['candidates'][report['selected']]

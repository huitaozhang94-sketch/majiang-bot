"""Current native replacement evidence changes only the offered selfdraw."""
import copy
import json
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import decision_value as V


def case():
    rows = json.loads((ROOT / 'diagnostics/20261117-profit-integration/real-followup-v2/missing-rule-win-cases.json').read_text(encoding='utf8'))
    return copy.deepcopy(rows[1]['observed_public_request'])


def bind(state):
    groups = sorted(sorted(C.tile_to_engine(t) for t in m['tiles']) for m in state['melds'])
    return {'schema': 'native-current-draw-v1', 'seat': state['my_index'], 'round': state['round_number'],
            'tile': C.tile_to_engine(state['drawn_tile']), 'hand': sorted(C.hand_from_state(state)),
            'melds': groups, 'replacement': True}


def test_confirmed_native_replacement_draw_scores_current_win_only():
    b = case();s = b['state'];before = copy.deepcopy(b)
    s['rule_context']['current_draw'] = bind(s)
    h = C.hand_from_state(s);tile = C.tile_to_engine(s['drawn_tile'])
    v = V.winning_value(h, len(s['melds']), s, winning_tile=tile, win_kind='self_draw')
    assert v['fan'] == 4 and '杠上花' in v['name']
    unbound = V.winning_value(h, len(s['melds']), before['state'], winning_tile=tile, win_kind='self_draw')
    assert unbound['fan'] == 2 and '杠上花' not in unbound['name']
    h.remove(tile)
    assert all('杠上花' not in w['name'] for w in V.live_waits(h, len(s['melds']), s).values())


@pytest.mark.parametrize('change', ['seat', 'round', 'tile', 'hand', 'melds', 'not_turn', 'no_draw', 'ron'])
def test_stale_or_non_selfdraw_evidence_cannot_add_replacement_bonus(change):
    b = case();s = b['state'];proof = bind(s);s['rule_context']['current_draw'] = proof
    if change in ('seat','round','tile'): proof[change] += 1
    elif change == 'hand': proof['hand'] = proof['hand'][1:]
    elif change == 'melds': proof['melds'] = []
    elif change == 'not_turn': s['is_my_turn'] = False
    elif change == 'no_draw': s['has_drawn'] = False
    h = C.hand_from_state(s)
    r = V.winning_value(h,len(s['melds']),s,winning_tile=C.tile_to_engine(s['drawn_tile']),
                        win_kind='discard_win' if change=='ron' else 'self_draw')
    assert r['fan'] == 2 and '杠上花' not in r['name']


def test_missing_room_rules_are_explicit_in_current_hu_explanation():
    b = case()
    r = C.decide_state(b)
    a = r['analysis']
    assert a['hu_value']['room_rules_status']['status'] == 'missing'
    assert '房间规则' in a['explanation'] and '未同步' in a['explanation']
    assert a['hu_value'].get('estimated_total_income') is None


def test_bound_rx_draw_identity_survives_missing_legacy_drawn_tile_hint():
    b=case();s=b['state'];s['rule_context']['current_draw']=bind(s)
    s['drawn_tile']=None
    v=C._describe_win_value(b,{'action_type':'zimo'})
    assert v['base_fan']==4 and '杠上花' in v['fan_name']


def test_direct_server_import_without_workspace_on_python_path():
    import subprocess
    script = 'import sys;sys.path[:0]=' + repr([str(ROOT/'srv'),str(ROOT/'engine')]) + ';import decider'
    r = subprocess.run([sys.executable,'-I','-c',script],capture_output=True,text=True)
    assert r.returncode==0,r.stderr

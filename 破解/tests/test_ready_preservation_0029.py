"""Actual November 14 defensive discards must preserve a live ready hand."""
import json
from pathlib import Path
import sys
import pytest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C

CASES = json.loads((ROOT/'tests/fixtures/ready_defense_0029.json').read_text(encoding='utf8'))

@pytest.mark.parametrize('case', CASES, ids=lambda case: case['ts'])
def test_real_defense_keeps_live_ready(case):
    result = C.decide_state(case['body'])
    assert result['analysis']['shanten'] == 0
    assert sum(result['analysis']['waits'].values()) > 0
    assert result['tile_label'] != case['previous_action']
    assert not result['analysis']['ready_defense_comparison']['selected_retreat']
    assert '优先保听' in result['analysis']['explanation']

def test_approved_flush_chase_keeps_its_attack_value_when_common_lack_safe():
    body = json.loads((ROOT/'tests/fixtures/big_hand_real.json').read_text(encoding='utf8'))['body']
    me = body['state']['my_index']
    body['state']['dingque_suits'] = {str(i): (body['state']['dingque_suit'] if i == me else 2)
                                      for i in range(4)}
    body.pop('big_hand', None)  # legacy request uses its existing flush comparison
    with patch('defense.threat_level', return_value=.5):
        reply = C.decide_state(body)
    approved = {c['discard'] for c in reply['analysis']['flush_comparison']['choices']}
    assert reply['tile_label'] in approved & {'Tile(tiao,1)', 'Tile(tiao,3)'}
    selected = next(x for x in reply['analysis']['decision_candidates'] if x['tile'] == reply['tile_label'])
    assert selected['window_attack'] > 0
    assert not selected.get('attack_lower_bound', False)
    assert not reply['analysis']['defensive_escape']
    assert reply['analysis']['value_chase']

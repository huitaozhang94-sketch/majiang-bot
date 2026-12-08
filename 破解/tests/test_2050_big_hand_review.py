import json
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import decider as C
import mj_engine as E

def fixture(at='20:50:33'):
    rows=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-2050-review/public-decisions.json').read_text(encoding='utf8'))
    return next(r['body'] for r in rows if r['ts'].endswith(at) and r['response']['action_type']=='hu')

def test_konged_nine_cannot_form_789_sequence():
    b=fixture();s=b['state'];hand=C.hand_from_state(s)+[1]
    r=E.calc_fan(hand,1,open_melds=[[17]*4],room_options=s['room_options'])
    assert r['fan']==2 and '一条龙' not in r['name']

def test_genuine_three_sequence_straight_is_preserved():
    r=E.calc_fan(E.parse_hand('123456789万11122筒'))
    assert '一条龙' in r['name']

def test_manual_flush_unfinished_does_not_blindly_recommend_taking_win():
    b=fixture();r=C.decide_state(b);a=r['analysis']
    assert r['action_type']=='hu' and a['hu_value']['base_fan']==2
    assert 'AI建议收下当前胡牌' not in a['explanation']
    assert '尚未完成' in a['explanation']
    chase=a['hu_value']['flush_route']['next_draw_ready']
    assert chase['draws'] and chase['unseen_improving_upper']>0
    assert all(t['fan_min']>=8 for t in chase['draws'])

def test_complete_flush_remains_win_proposal():
    r=C.decide_state(fixture('20:51:25'))
    assert r['action_type']=='hu'
    assert r['analysis']['hu_value']['base_fan']==8
    assert '清一色' in r['analysis']['hu_value']['fan_name']

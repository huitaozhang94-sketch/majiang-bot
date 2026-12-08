import copy
import json
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import decider as C
import mj_engine as E

def case():
    return copy.deepcopy(json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-unified-net-value/kaixin5-own-case.json').read_text(encoding='utf8'))['body'])

def test_real_2108_selfdraw_must_match_native32_per_payer():
    b=case();before=copy.deepcopy(b);r=C.decide_state(b)
    assert r['action_type']=='zimo' and b==before
    v=r['analysis']['hu_value']
    assert v['base_fan']==16 and v['known_pattern_per_payer_estimate']==32
    assert '夹心五' in v['fan_name']
    assert v['estimated_payer_count']==2 and v['estimated_total_income']==64

def test_kaixin_requires_winning_five_in_same_suit456_and_enabled_switch():
    b=case();h=C.hand_from_state(b['state'])
    for suit in range(3):
        rotated=[suit*9+c%9 for c in h]
        on=E.calc_fan(rotated,room_options={'byKaXinWu':1},context={'winning_tile':suit*9+4})
        off=E.calc_fan(rotated,room_options={'byKaXinWu':0},context={'winning_tile':suit*9+4})
        wrong=E.calc_fan(rotated,room_options={'byKaXinWu':1},context={'winning_tile':suit*9+3})
        absent=E.calc_fan(rotated,room_options={'byKaXinWu':1})
        assert on['fan']==2*off['fan'] and '夹心五' in on['name']
        assert wrong['fan']==off['fan']==absent['fan']

def test_wait_values_include_actual_winning_tile_in_cache_key():
    b=case();s=b['state'];h=C.hand_from_state(s);h.remove(13)
    s['hand']=[C.V.tile(c) for c in h]
    waits=C.V.live_waits(h,0,s)
    assert waits[13]['fan']==16 and '夹心五' in waits[13]['name']
    s['room_options']['byKaXinWu']=0
    assert C.V.live_waits(h,0,s)[13]['fan']==8

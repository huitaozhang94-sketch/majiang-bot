import json
from pathlib import Path
import sys
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import decider as C
import manual_strategy as M
import big_hand_strategy as B

def real(at):
    rows=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-pairs-route-risk/real-cases.json').read_text(encoding='utf8'))
    return next(r['body'] for r in rows if r['ts'].endswith(at))

def test_real_exchange_retains_66_when_structure_ties():
    b=real('21:06:56');r=C.decide_huanpai(C.hand_from_state(b['state']),b['state'])
    assert 'Tile(tiao,6)' not in r['huanpai_tiles']
    assert r['exchange_pairs']['split_pairs']==0

def test_exchange_still_may_send_whole_pair_to_clear_only_three_side_tiles():
    r=C.decide_huanpai(C.E.parse_hand('122万1122334455筒'))
    assert r['huanpai_tiles']==['Tile(wan,1)','Tile(wan,2)','Tile(wan,2)']
    assert r['exchange_pairs']['whole_pairs_sent']==1

def test_early_auto_flush_does_not_require_one_shanten():
    b=real('21:07:26');b['manual_plan']['mode']='auto';b['manual_plan']['suit']=None
    h=C.hand_from_state(b['state'])
    with patch('strategy_value.loss_pressure',side_effect=lambda state,seat,codes,profiles:({c:0. for c in codes},{})):
        r=B.apply_big_hand(b,C._discard_resp(17,h,0,state=b['state']))
    assert r['tile_label'].startswith('Tile(tiao,')
    assert r['analysis']['big_hand_policy']['reason_code']=='early_flush_structure'

def test_real_early_flush_rejects_increased_pressure():
    b=real('21:07:26');b['manual_plan']['mode']='auto';b['manual_plan']['suit']=None
    h=C.hand_from_state(b['state']);r=B.apply_big_hand(b,C._discard_resp(17,h,0,state=b['state']))
    assert r['tile_label']=='Tile(tong,9)'
    assert r['analysis']['big_hand_policy']['reason_code']=='early_flush_risk_rejected'

def test_manual_risk_has_real_effect_beyond_tie_breaking():
    import manual_risk as R
    s={'my_index':0,'remaining_tiles':12,'melds':[],'dingque_suit':2}
    h=C.E.parse_hand('123456789万12345筒')
    with patch('defense.threat_level',return_value=.9),patch('infer.infer_all',return_value={}),patch('strategy_value.loss_pressure',return_value=({0:2.,9:.05},{})):
        choice,meta=R.guard(h,s,0,{0:(1,2),9:(2,2)},C)
    assert choice==9 and meta['changed'] and meta['basis']

def test_manual_risk_preserves_live_ready_and_forced_lack():
    import manual_risk as R
    h=C.E.parse_hand('1112345678999万2筒')
    s={'my_index':0,'remaining_tiles':12,'melds':[],'dingque_suit':2}
    with patch('defense.threat_level',return_value=.9),patch('infer.infer_all',return_value={}),patch('strategy_value.loss_pressure',return_value=({0:0.,10:2.},{})),patch.object(C.V,'live_waits',side_effect=lambda rest,*a,**kw: {1:{'count':1}} if 10 not in rest else {}):
        chosen,meta=R.guard(h,s,10,{0:(1,2),10:(1,2)},C)
    assert chosen==10
    s['dingque_suit']=1
    chosen,meta=R.guard(h,s,10,{0:(1,2),10:(1,2)},C,forced=True)
    assert chosen==10

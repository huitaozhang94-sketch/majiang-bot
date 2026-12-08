import json
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import decider as C

def test_pung_cost_distinguishes_lost_eligibility_from_real_fan():
    row=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-pung3-review/case.json').read_text(encoding='utf8'))
    cost=C._describe_pung_cost(row['body'],{'action_type':'peng','tile_label':'Tile(wan,3)'})
    assert cost['menqing_lost'] and cost['seven_pairs_eligibility_lost']
    assert cost['shanten_before']==cost['shanten_after']==2
    assert cost['ready_fan_before'] is None and cost['ready_fan_after'] is None

def test_room_without_menqing_bonus_does_not_claim_value_loss():
    row=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-pung3-review/case.json').read_text(encoding='utf8'))
    row['body']['state']['room_options']['byMenQingZhongZhang']=0
    cost=C._describe_pung_cost(row['body'],{'action_type':'peng','tile_label':'Tile(wan,3)'})
    assert not cost['menqing_lost']

def test_actual_call_reply_displays_cost_after_already_open_hand():
    row=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-call-pattern-cost/open-pung-case.json').read_text(encoding='utf8'))
    reply=C.decide_state(row['body'])
    assert reply['action_type']=='peng'
    assert not reply['analysis']['call_pattern_cost']['menqing_lost']
    assert '番值代价：这次明碰会失去门清' not in reply['analysis']['explanation']
    assert '未来大牌番值未完成估值' in reply['analysis']['explanation']

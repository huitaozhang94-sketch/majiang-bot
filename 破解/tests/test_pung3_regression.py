import json
from pathlib import Path
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
import decider as C

def test_real_pung3_refuses_equal_shanten_with_fewer_improving_copies():
    r=json.loads((Path(__file__).resolve().parents[1]/'diagnostics/20261116-pung3-review/case.json').read_text(encoding='utf8'))
    b=r['body'];new=C.decide_state(b)
    assert new['action_type']=='guo'
    compare=new['analysis']['call_comparison']
    assert compare['shanten_before']==compare['shanten_after']==2
    assert compare['outs_before']==12 and compare['outs_after']==9

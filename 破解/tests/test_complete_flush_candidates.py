import copy
import importlib
import importlib.util
import json
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/p) for p in ('srv','engine')]
import decider as C
import strategy_value as S
from tile_state import visible_counts


def module():
    assert importlib.util.find_spec('live_advice.complete_flush_candidates') is not None,'direct-clear flush candidate is missing'
    return importlib.import_module('live_advice.complete_flush_candidates')


def test_actual_equal_shanten_direct_clear_is_present_with_complete_public_paths():
    M=module();body=json.loads((ROOT/'tests/fixtures/direct_flush_20261118.json').read_text('utf-8'))['body']
    state=body['state'];before=copy.deepcopy(body);hand=C.hand_from_state(state);mk=len(state['melds'])
    visible=visible_counts(state);pool=sum(max(0,4-visible.get(c,0)) for c in range(27))
    baseline=C.E.parse_hand('9条')[0]
    routes=M.BASE._routes(hand,mk,state,visible,pool,baseline,monotonic()+5,C)
    assert routes is not None
    direct=next(r for r in routes if r['tile']=='Tile(tong,5)' and r['route']=='FLUSH')
    assert direct['shanten']==1 and direct['clearance']=='already_cleared'
    assert direct['path_count']>0 and direct['first_draw_copies']>0
    rest=list(hand);rest.remove(C.E.parse_hand('5筒')[0])
    ordinary=S.one_shanten_values(rest,mk,state,visible,pool,monotonic()+5)
    assert ordinary is not None
    for horizon in M.BASE.WINDOWS:
        assert abs(direct['windows'][horizon]-ordinary[horizon])<1e-10
    assert body==before


def test_timeout_discards_entire_pool_and_auto_overlay_preserves_manual_priority():
    M=module();row=json.loads((ROOT/'tests/fixtures/direct_flush_20261118.json').read_text('utf-8'))
    state=row['body']['state'];hand=C.hand_from_state(state);vis=visible_counts(state)
    assert M.BASE._routes(hand,len(state['melds']),state,vis,71,26,monotonic()-1,C) is None
    body=copy.deepcopy(row['body']);body['manual_plan']['mode']='flush';body['manual_plan']['suit']=2
    response=copy.deepcopy(row['response']);result=M.apply_big_hand(body,response)
    assert result['tile_label']==response['tile_label']
    assert result['analysis']['big_hand_policy']['reason_code']=='manual_plan_priority'


def test_direct_clearance_is_recorded_even_when_it_is_the_baseline():
    M=module()
    body=json.loads((ROOT/'tests/fixtures/direct_flush_20261118.json').read_text('utf-8'))['body']
    state=body['state']
    hand=C.hand_from_state(state)
    visible=visible_counts(state)
    pool=108-sum(visible.values())
    five_dots=C.E.parse_hand('5筒')[0]
    routes=M.BASE._routes(hand, len(state['melds']), state, visible, pool, five_dots, monotonic()+5, C)
    assert [r['code'] for r in routes if r.get('clearance')=='already_cleared']==[five_dots]


def test_pure_hand_cannot_discard_its_last_off_suit_tile():
    M=module()
    state=json.loads((ROOT/'tests/fixtures/direct_flush_20261118.json').read_text('utf-8'))['body']['state']
    state['hand'][-1]={'suit':2,'rank':7}
    hand=C.hand_from_state(state)
    visible=visible_counts(state)
    routes=M.BASE._routes(hand, len(state['melds']), state, visible, 108-sum(visible.values()),
                          hand[0], monotonic()+5, C)
    assert routes is not None
    assert all(r.get('clearance')!='already_cleared' for r in routes)

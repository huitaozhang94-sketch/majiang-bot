"""Public fields from 17 November 21:38:49, decision 2802, with hypothetical swaps."""
from collections import Counter
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
from live_advice import clear_triplet_waits, exchange_stock, route_material
from public_feasibility import inventory_evidence
from training.net_environment import NATIVE_OPTIONS


def tiles(codes):
    return [C.V.tile(c) for c in codes]


def group(kind, code, size, source):
    return dict(type=kind, tiles=tiles([code]*size), from_who=source)


@pytest.fixture
def moment():
    # Hero P2 has exposed 2/7/9 wan and currently holds 4/4/5/6 wan, 7 dots.
    history = {
        '0': [17,9,11,9,26,16,18,7], '1': [16,3,9,17,5,4,0,6,8,13,2],
        '2': [26,19,18,9,25,25,17,1,15,15], '3': [22,1,21,5,5,7,26,7,23],
    }
    state = dict(
        hand=tiles([3,3,4,5,15]),
        melds=[group('peng',1,3,3), group('peng',6,3,1), group('peng',8,3,1)],
        opponent_melds={'1':[group('gang',22,4,3)],
                        '0':[group('peng',19,3,2),group('gang',21,4,3),group('gang',0,4,1)]},
        river=tiles([16,26,3,17,9,18,9,9,17,25,5,11,5,25,5,9,4,17,7,26,16,1,26,18,15,7,7,13,15,23,2]),
        discards={p:tiles(codes) for p,codes in history.items()},
        my_index=2, remaining_tiles=22, dingque_suit=2, dingque_suits={'0':1,'1':1,'2':2,'3':2},
        won_players=[0], present_seats=[0,1,2,3], is_my_turn=True, game_over=False,
        room_options=dict(NATIVE_OPTIONS, byChaHuaZhuXianZhi=1),
    )
    body=dict(state=state, available=['discard'], ruleset='sichuan', manual_plan={'mode':'auto'})
    response=route_material.annotate(body,dict(action_type='discard',tile_label=C.label_of(15),analysis={'shanten':0}),C)
    assert any(r['pattern']=='清对' and r['suit']==0 and r['missing']==2
               for r in response['analysis']['route_material']['candidates'])
    visible=inventory_evidence(state)
    assert visible['verified']
    now=C.V.live_waits([3,3,4,5],3,state,visible['counts'])
    assert {c:w['count'] for c,w in now.items()}=={3:1,6:1}
    return body,response


def test_both_current_waits_are_in_the_retired_receivers_hand(moment):
    body,response=moment
    swap=((0,3,6),2)  # Hypothetical opposite transfer to retired P0.
    bounds=exchange_stock.limits(body['state'],swap)
    assert {c:bounds[c]['future_access_max'] for c in (3,6)}=={3:0,6:0}
    assert clear_triplet_waits.annotate(body,response,C,swap) is response
    assert 'clear_triplet_continuation' not in response['analysis']


def test_one_retired_current_wait_preserves_the_other_and_excludes_dead_future_wait(moment):
    body,response=moment
    swap=((0,0,3),2)
    bounds=exchange_stock.limits(body['state'],swap)
    assert bounds[3]['future_access_max']==0 and 6 not in bounds
    result=clear_triplet_waits.annotate(body,response,C,swap)
    view=result['analysis']['clear_triplet_continuation']
    assert view['shown']['draw']==4 and view['shown']['discard']==5
    assert {w['tile'] for w in view['shown']['waits']}=={4}
    assert all(w['tile']!=3 for example in view['examples'] for w in example['waits'])
    assert result['tile_label']==response['tile_label']


def test_winning_next_draw_is_never_presented_as_a_conversion_branch(moment):
    body,response=moment
    # Drawing 4 wan already wins. It *would* produce a plausible single wait
    # for 5 wan after dropping 6 wan, so the exclusion changes the output.
    assert C.E.is_hu([3,3,3,4,5],3)
    assert clear_triplet_waits._triplet_waits(Counter([3,3,3,4]),0)==[4]
    view=clear_triplet_waits.annotate(body,response,C,None)['analysis']['clear_triplet_continuation']
    assert {entry['draw'] for entry in view['examples']}=={4}  # Only 5 wan.
    assert {w['tile'] for w in view['shown']['waits']}=={3,4}


def test_improvement_tile_in_retired_hand_cannot_be_the_next_self_draw(moment):
    body,response=moment
    swap=((0,4,4),2)
    bounds=exchange_stock.limits(body['state'],swap)
    assert bounds[4]['wall_max']==0 and 3 not in bounds and 6 not in bounds
    assert clear_triplet_waits.annotate(body,response,C,swap) is response

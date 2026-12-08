import copy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C
from live_advice import public_board_review as board


def test_current_fourth_copy_is_winnable_even_with_zero_future_sources():
    fixture = json.loads((ROOT/'tests/fixtures/flush_2233.json').read_text(encoding='utf8'))
    body = next(r['body'] for r in fixture if r['ts'].endswith('22:33:39'))
    state = body['state']
    state['river'].append(C.V.tile(17))
    response = {'action_type':'hu', 'tile_label':C.label_of(17)}
    inventory = C.WI.describe(body, response)
    response['analysis'] = {'wait_inventory':inventory}
    original = copy.deepcopy(body)
    out = board.review(dict(body, ruleset='sichuan'), response, C)
    data = out['analysis']['wait_inventory']
    assert data['current_win']['available_now']
    assert out['action_type'] == 'hu'
    assert '当前这张' in data['display_text']
    assert next(r['unseen'] for r in data['waits'] if r['tile'] == C.label_of(17)) == 0
    assert body == original


def test_new_offer_missing_from_river_is_counted_once_for_future():
    fixture = json.loads((ROOT/'tests/fixtures/flush_2233.json').read_text(encoding='utf8'))
    body = next(r['body'] for r in fixture if r['ts'].endswith('22:33:39'))
    state = body['state']
    state['pending_tile'] = C.V.tile(17)
    state['river'] = [t for t in state['river'] if C.tile_to_engine(t) != 17]
    for seat, history in state['discards'].items():
        state['discards'][seat] = [t for t in history if C.tile_to_engine(t) != 17]
    inventory = C.WI.describe(body, dict(action_type='hu', tile_label=C.label_of(17)))
    snapshot = board._future_board(state, inventory, C)
    assert [C.tile_to_engine(t) for t in snapshot['river']].count(17) == 1
    assert all(C.tile_to_engine(t) != 17 for t in state['river'])
    assert board._future_board(snapshot, inventory, C) is snapshot

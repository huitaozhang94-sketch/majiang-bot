import copy
import json
from pathlib import Path

import pytest

from live_advice.public_wall import snapshot_wall


def recorded_state():
    path = Path(__file__).parent / 'fixtures' / 'direct_flush_20261118.json'
    return json.loads(path.read_text('utf-8'))['body']['state']


def test_full_board_at_twenty_nineteen_after_peng():
    state = recorded_state()
    original = copy.deepcopy(state)
    wall = snapshot_wall(state)
    assert wall['tiles'] == 47
    assert wall['reported_tiles'] == 53
    assert wall['meld_tiles'] == 20
    assert wall['concealed_tiles'] == 35
    assert state == original


@pytest.mark.parametrize('mutate', [
    lambda s: s.update(won_players=[1]),
    lambda s: s.update(is_my_turn=False),
    lambda s: s.update(present_seats=[1, 2, 3]),
    lambda s: s['opponent_melds']['0'].clear(),
    lambda s: s.pop('river'),
    lambda s: s['river'].append({'suit': 'tong', 'rank': 6}),
    lambda s: s['melds'][0].update(tiles=[]),
    lambda s: s['hand'].pop(),
])
def test_ambiguous_board_keeps_reported_horizon(mutate):
    state = recorded_state()
    mutate(state)
    assert snapshot_wall(state) is None


def retired_body():
    """Construct a fully auditable discard frame using the checked four-seat fixture."""
    path = Path(__file__).parent / 'fixtures' / 'direct_flush_20261118.json'
    body = json.loads(path.read_text('utf-8'))['body']
    from training.evening_room_environment import EveningRoomEnvironment
    state = body['state']
    state['room_options'] = EveningRoomEnvironment(0)._known_room_options()
    state['won_players'] = [next(p for p in range(4) if p != state['my_index'])]
    state['turn_counts'] = {str(p):len(state['discards'][str(p)]) for p in range(4)}
    return body


def test_report_uses_public_interval_without_selecting_a_point():
    from live_advice.public_wall import retired_wall_bounds
    b=retired_body()
    before=copy.deepcopy(b)
    note=retired_wall_bounds(b)
    assert (note['reported_tiles'],note['lower'],note['upper']) == (53,46,47)
    assert note['mode']=='display_only' and '已胡者自摸人数未确认' in note['display_text']
    assert b==before and snapshot_wall(b['state']) is None
    s=b['state'];s['won_players']=[p for p in range(4) if p!=s['my_index']][:2]
    assert retired_wall_bounds(b)['lower']==45
    for n in (45,46,47):
        s['remaining_tiles']=n
        assert retired_wall_bounds(b) is None
        comparison = retired_wall_bounds(b, include_consistent=True)
        assert (comparison['lower'], comparison['upper']) == (45, 47)
    s['remaining_tiles']=44
    assert retired_wall_bounds(b)['lower']==45


@pytest.mark.parametrize('mutate', [
    lambda b,s:b.update(ruleset='guobiao'), lambda b,s:b.update(available=['gang','discard']),
    lambda b,s:s['room_options'].pop('byChaHuaZhuXianZhi'), lambda b,s:s.update(won_players=[]),
    lambda b,s:s.update(won_players=[s['my_index']]), lambda b,s:s.update(won_players=[True]),
    lambda b,s:s.update(won_players=[0,0]), lambda b,s:s.update(is_my_turn=False),
    lambda b,s:s.update(game_over=True), lambda b,s:s.update(pending_actions=['peng']),
    lambda b,s:s.update(current_player=(s['my_index']+1)%4),
    lambda b,s:s.update(remaining_tiles=True), lambda b,s:s['turn_counts'].pop('0'),
    lambda b,s:s['turn_counts'].update({'0':s['turn_counts']['0']+1}),
    lambda b,s:s['discards'].pop('0'), lambda b,s:s.update(pending_tile={'suit':0,'rank':1}),
    lambda b,s:s['melds'][0].update(from_who=s['my_index']),
    lambda b,s:s['melds'][0].update(from_who=next(
        p for p in range(4) if p!=s['my_index'] and s['melds'][0]['tiles'][0] not in s['discards'][str(p)])),
    lambda b,s:s['hand'].pop(), lambda b,s:s['river'].pop(),
])
def test_invalid_or_unconfirmed_retired_inventory_is_silent(mutate):
    from live_advice.public_wall import retired_wall_bounds
    b=retired_body()
    mutate(b,b['state'])
    assert retired_wall_bounds(b) is None

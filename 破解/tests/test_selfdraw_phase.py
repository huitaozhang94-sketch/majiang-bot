import sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'srv'), str(ROOT/'engine')]
import decider as C


def body(menu, drawn):
    tile = lambda code: {'suit': code//9, 'rank': code%9+1}
    state = {'hand': [tile(c) for c in [2,3,3,3,4,4,5,6]],
             'melds': [{'type':'peng','tiles':[tile(c)]*3} for c in [8,26]],
             'dingque_suit':1,'my_index':1,'is_my_turn':True,
             'river':[], 'opponent_melds':{}, 'remaining_tiles':30}
    if drawn is not None: state['has_drawn'] = drawn
    return {'state':state,'available':menu}


@pytest.mark.parametrize('menu', [['discard'], ['zimo','discard'], ['hu','discard'], ['tang','discard']])
def test_no_selfdraw_without_draw_even_when_menu_is_stale(menu):
    result = C._decide_state(body(menu, False))
    assert result['action_type'] not in ('zimo','hu')


@pytest.mark.parametrize('drawn', [True,None])
def test_drawn_and_legacy_complete_hands_still_selfdraw(drawn):
    assert C._decide_state(body(['discard'], drawn))['action_type']=='zimo'


@pytest.mark.parametrize('turn', [False,None])
def test_stale_selfdraw_menu_without_draw_or_confirmed_turn(turn):
    request=body(['zimo','discard'],False)
    request['state']['is_my_turn']=turn
    assert C._decide_state(request)['action_type'] not in ('zimo','hu')

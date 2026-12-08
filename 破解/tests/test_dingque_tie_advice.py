from copy import deepcopy

from live_advice.dingque_tie_advice import annotate
from srv.tile_state import tile_code


def case():
    codes = [3, 6, 7, 7, 21, 21, 22, 26, 9, 9, 13, 16, 17]
    body = {'ruleset':'sichuan', 'available':['dingquewan','dingquetong','dingquetiao'],
            'state':{'hand':[{'suit':c//9,'rank':c%9+1} for c in codes]}}
    return body, {'suit':0, 'action_type':'dingquewan', 'analysis':{'explanation':'原建议'}}


def test_tie_preview_keeps_native_action_and_explains_the_actual_comparison():
    body, response = case()
    original = deepcopy((body, response))
    got = annotate(body, response)
    note = got['analysis']['dingque_tie_advice']
    assert (got['action_type'], got['suit']) == ('dingquewan', 0)
    assert (note['alternate'], note['shared_lack_count'], note['mode']) == (2, 4, 'display_only')
    assert note['alternate_clearing_turns'] < note['native_clearing_turns']
    assert note['alternate_after_shanten'] > note['native_after_shanten']
    assert '自动仍缺万' in got['analysis']['explanation']
    assert (body, response) == original


def test_no_preview_after_dingque_or_when_suit_counts_are_distinct():
    body, response = case()
    body['state']['dingque_suit'] = 0
    assert annotate(body, response) is response
    body['state'].pop('dingque_suit')
    cards = body['state']['hand']
    assert tile_code(cards[0]) == 3
    cards[0] = {'suit':1,'rank':6}
    assert annotate(body, response) is response

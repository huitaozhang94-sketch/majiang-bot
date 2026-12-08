from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
from live_advice import route_material as R


def state(codes):
    return dict(my_index=0, hand=[C.V.tile(c) for c in codes], melds=[], river=[], discards={},
                opponent_melds={}, game_over=False, won_players=[], dingque_suit=1,
                dingque_suits={'0':1,'1':2,'2':2,'3':2})


def test_three_peers_lack_weak_suit_keeps_it_as_an_alternative():
    s = state([0,0,1,2,3,4,5,5,6,7,18,19,22])
    r = R.describe(dict(state=s,ruleset='sichuan'),dict(action_type='dingquetong'),C)
    bamboo = next(row for row in r['candidates'] if (row['pattern'],row['suit']) == ('清一色',2))
    assert bamboo['opponents_lacking_suit'] == [1,2,3] and bamboo['missing'] >= 11
    assert '三家均缺条' in r['explanation']
    s['won_players'] = [3]
    assert '三家均缺条' not in R.describe(dict(state=s,ruleset='sichuan'),dict(action_type='dingquetong'),C)['explanation']


def test_opening_route_can_use_a_complete_hand_before_seat_assignment():
    s=state([3,5,8,8,9,9,13,13,17,19,21,24,25])
    s.update(my_index=-1,dingque_suit=None,dingque_suits={})
    b=dict(state=s,ruleset='sichuan',available=['huanpai'])
    original=dict(action_type='huanpai',huanpai_tiles=['Tile(tiao,2)','Tile(tiao,7)','Tile(tiao,8)'])
    route=R.annotate(b,original,C)['analysis']['route_material']
    assert route['unknown_lack'] and not route['active_opponents']
    assert {c['pattern'] for c in route['candidates']} >= {'七对','清一色','对对胡'}
    assert all(not c['opponents_lacking_suit'] for c in route['candidates'])
    assert R.annotate(b,original,C)['huanpai_tiles']==original['huanpai_tiles']
    for fields in ({'river':[C.V.tile(8)]},{'discards':{'2':[C.V.tile(8)]}},
                   {'hand':[C.V.tile(0)]*13},{'dingque_suits':{'2':0}},{'my_index':9}):
        assert R.annotate(dict(b,state=dict(s,**fields)),original,C) is original


def test_mixed_straight_all_triplets_and_room_switch():
    h = (0,1,2,3,4,5,6,7,8,18,18,18,19,19)
    visible = tuple(Counter(h)[c] for c in range(27))
    routes = R._distances(h, visible, (), 1, True)
    assert ('一条龙',0,0) in routes and ('清一色',0,0) not in routes
    assert not any(row[0]=='一条龙' for row in R._distances(h,visible,(),1,False))
    # Existing pung plus three concealed triplets and an eye.
    h = (0,0,0,1,1,1,2,2,2,3,3)
    visible = tuple(Counter(h+(18,18,18))[c] for c in range(27))
    assert ('对对胡',None,0) in R._distances(h,visible,(18,),1,True)
    assert not any(row[0]=='七对' for row in R._distances(h,visible,(18,),1,True))


def test_dead_run_and_current_offer_do_not_get_opening_advice():
    h = (0,1,2,3,5,6,7,8,18,18,18,19,19)
    visible = tuple(Counter(h+(4,4,4,4))[c] for c in range(27))
    assert not any(row[:2] == ('一条龙', 0) for row in R._distances(h,visible,(),1,True))
    assert R.describe(dict(state=state(h),ruleset='sichuan'),dict(action_type='hu'),C) is None


def test_terminals_route_accepts_123_and_789_with_terminal_eye():
    hand = (0,1,2,6,7,8,18,19,20,24,25,26,8,8)
    visible = tuple(Counter(hand)[c] for c in range(27))
    assert ('带幺九', None, 0) in R._distances(hand,visible,(),1,True,True)
    assert all(r[0] != '带幺九' for r in R._distances(hand,visible,(),1,True,False))


def test_incomplete_public_state_preserves_action_and_existing_analysis():
    base = state([0,0,1,2,3,4,5,5,6,7,18,19,22])
    original = dict(action_type='dingquetong', analysis={'explanation':'原建议'})
    for fields in ({'won_players': 2}, {'room_options': 1}, {'hand': 13},
                   {'melds': [{'type':'peng','tiles':2}], 'hand':base['hand'][:-3]}):
        assert R.annotate(dict(state=dict(base, **fields),ruleset='sichuan'), original, C) is original


def test_clear_triplets_counts_own_pung_and_kong_and_current_discard():
    # Two exposed same-suit sets leave two concealed pungs and an eye.
    s = state([9,10,10,11,11,11,12,13])
    s.update(dingque_suit=0,dingque_suits={'0':0,'1':0,'2':0,'3':0})
    s['melds'] = [dict(type='gang',tiles=[C.V.tile(16)]*4),
                  dict(type='peng',tiles=[C.V.tile(14)]*3)]
    b = dict(ruleset='sichuan',state=s)
    for discard,distance in ((9,2),(11,3)):
        original = dict(action_type='discard',tile_label=C.label_of(discard))
        out = R.annotate(b,original,C)
        info = out['analysis']['route_material']
        row, = [r for r in info['candidates'] if r['pattern']=='清对']
        assert (row['suit'],row['missing'],row['opponents_lacking_suit']) == (1,distance,[])
        assert '清对筒补%d张' % distance in info['explanation']
        assert out['tile_label']==original['tile_label']
    # A fixed off-suit meld makes every pure-triplet completion impossible.
    s['melds'][1]['tiles'] = [C.V.tile(23)]*3
    info = R.describe(b,dict(action_type='discard',tile_label=C.label_of(9)),C)
    assert all(row['pattern']!='清对' for row in info['candidates'])


def test_four_exposed_sets_respect_stock_for_the_same_suit_eye():
    groups=(0,1,2,3)
    hand=(4,)
    visible=[0]*27
    for t in groups:
        visible[t]=3
    visible[4]=3
    assert ('清对',0,1) in R._distances(hand,tuple(visible),groups,1,False)
    # The last copy of the singleton has appeared. A new eye needs two new
    # copies of some *other* in-suit tile. A kong never provides spare copies.
    visible[4]=4
    assert ('清对',0,2) in R._distances(hand,tuple(visible),groups,1,False)
    for t in range(5,9):
        visible[t]=3
    assert not any(row[0]=='清对' for row in R._distances(hand,tuple(visible),groups,1,False))
    assert any(row[0]=='对对胡' for row in R._distances(hand,tuple(visible),groups,1,False))
    assert not any(row[0]=='清对' for row in R._distances(hand,tuple(visible),groups,0,False))


def test_pure_triplet_distance_agrees_with_all_complete_single_suit_targets():
    from itertools import combinations
    from random import Random
    rng=Random(1933917)
    for groups in range(5):
        for _ in range(32):
            held=Counter({c:rng.randrange(5) for c in range(9)})
            caps=[rng.randrange(held[c],5) for c in range(9)]
            minima=[]
            for eye in range(9):
                if caps[eye]<2:
                    continue
                other=[c for c in range(9) if c!=eye and caps[c]>=3]
                for ids in combinations(other,4-groups):
                    minima.append(max(0,2-held[eye])+sum(max(0,3-held[c]) for c in ids))
            assert R._triplet_distance(held,caps,range(9),groups)==min(minima,default=None)

from collections import Counter
from itertools import combinations_with_replacement
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
import decider as C
from live_advice import legal_progress


def test_replay_lack_pairs_prevent_early_ready_until_enough_legal_tiles_arrive():
    # 2026-11-17 21:15:31, the 4-wan forced discard in a -68 point hand.
    cards=[3,5,5,8,8,9,9,13,13,17,21,21,23,24]
    river=[C.V.tile(c) for c in (17,10,22)]
    s=dict(hand=[C.V.tile(c) for c in cards],melds=[],opponent_melds={},is_my_turn=True,game_over=False,
           my_index=3,won_players=[],dingque_suit=0,present_seats=[0,1,2,3],river=river,
           discards={str(seat):[t] for seat,t in enumerate(river)})
    body=dict(ruleset='sichuan',available=['discard'],state=s)
    old=C._discard_resp(3,cards,0,state=s)
    old['analysis'].update(explanation='打法：快速听牌；出4万后1向听。\n机会：一向听。\n理由：先打定缺牌。',
                           chance_analysis={'selected':{'label':'Tile(wan,4)','shanten':1}})
    result=legal_progress.annotate(body,old,C)
    progress=result['analysis']['legal_progress']
    assert result['tile_label']==old['tile_label']=='Tile(wan,4)'
    assert progress['lack_tiles']==4 and old['analysis']['shanten']==1
    assert progress['minimum_acquisitions']==5 and result['analysis']['shanten']==4
    assert '1向听' not in result['analysis']['explanation'] and '一向听' not in result['analysis']['explanation']
    assert result['analysis']['chance_analysis']['selected']['shanten']==4
    assert all(not t.startswith('Tile(wan') for t in progress['improving_tiles'])
    assert result['analysis']['tile_analysis'][old['tile_label']]['ukeire']==sum(progress['improving_tiles'].values())


def test_matches_exhaustive_completion_and_every_improving_tile_with_two_open_groups():
    rng=random.Random(92)
    legal=list(range(18))
    sets=[(c,c,c) for c in legal]+[(c,c+1,c+2) for c in legal if c%9<=6]
    targets=set()
    for a,b in combinations_with_replacement(sets,2):
        for eye in legal:
            target=tuple(sorted((*a,*b,eye,eye)))
            if max(Counter(target).values())<=4:
                targets.add(target)
    counted=[Counter(t) for t in targets]
    for _ in range(8):
        hand=Counter(rng.sample([c for c in range(27) for _ in range(4)],7))
        held=tuple(hand[c] for c in range(27))
        unseen=tuple(rng.randrange(5-h) for h in held)
        feasible=[target for target in counted if all(n<=held[c]+unseen[c] for c,n in target.items())]
        best=min((sum((target-hand).values()) for target in feasible),default=None)
        cards=set().union(*(set(target-hand) for target in feasible if sum((target-hand).values())==best))
        expected=None if best is None else (best,{c:unseen[c] for c in cards})
        assert legal_progress.completion(held,unseen,2,2)==expected


def test_seven_pairs_supports_quad_and_rejects_known_dead_copies():
    held=tuple([4,2,2,0,0,0,0,0,0,2,2]+[0]*7+[1]+[0]*8)
    unseen=tuple(int(c in (3,11)) for c in range(27))
    assert legal_progress.completion(held,unseen,2,0) is None
    unseen=tuple(2 if c==3 else 0 for c in range(27))
    assert legal_progress.completion(held,unseen,2,0)==(2,{3:2})

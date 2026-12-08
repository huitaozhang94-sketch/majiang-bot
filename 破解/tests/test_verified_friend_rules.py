import copy
import sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/p) for p in ('srv','engine')]
from test_friend_kaixin5 import case
import decider as C

def clear_triplets_body(room='178644'):
    b=case();b['room']=room;s=b['state']
    s.update(hand=[C.V.tile(c) for c in [3,3,3,4,4]],
      melds=[{'type':'peng','tiles':[C.V.tile(c)]*3,'from_who':1} for c in (0,1,2)],
      is_my_turn=True,has_drawn=True,drawn_tile=C.V.tile(4),won_players=[],
      dingque_suit=2,dingque_suits={'0':2,'1':1,'2':1,'3':1},pending_actions=['zimo'])
    b['available']=['zimo'];return b

def test_confirmed_room_clear_triplets_is16_before_selfdraw_cap32():
    b=clear_triplets_body();old=copy.deepcopy(b);r=C.decide_state(b)
    assert b==old and r['action_type']=='zimo'
    assert r['analysis']['hu_value']['base_fan']==16
    assert r['analysis']['hu_value']['known_pattern_per_payer_estimate']==32

def test_other_room_does_not_inherit_a_verified_override():
    r=C.decide_state(clear_triplets_body('unknown-room'))
    assert r['analysis']['hu_value']['base_fan']==8

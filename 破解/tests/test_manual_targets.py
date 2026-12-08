import copy
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine'),str(ROOT/'native_ui')]
import decider as C
import manual_strategy as M

def body(spec,mode,suit=None,melds=None,available=None,**extra):
    state={'hand':[C.V.tile(t) for t in C.E.parse_hand(spec)],'melds':melds or [],
      'my_index':0,'is_my_turn':True,'dingque_suit':2,'remaining_tiles':40,
      'river':[],'discards':{'0':[],'1':[],'2':[],'3':[]},'opponent_melds':{}}
    state.update(extra)
    return {'state':state,'available':available or ['discard'],
      'manual_plan':{'mode':mode,'suit':suit,'generation':2,'scope_id':'manual-target-test'}}
def apply(b):return M.apply_manual_plan(b,{'action_type':'discard','tile_label':'Tile(wan,1)'})

def test_straight_keeps123456789_and_discards_side_material():
    b=body('123456789万12345筒','straight',0);old=copy.deepcopy(b)
    r=apply(b)
    assert r['action_type']=='discard' and r['tile_label'].startswith('Tile(tong,')
    assert r['analysis']['manual_plan']['status']=='active' and b==old

@pytest.mark.parametrize('mode',['dragon_pairs','clear_pairs','clear_dragon_pairs','triplets','clear_triplets',
 'gold_hook','clear_gold_hook','jiang_triplets','jiang_pairs','jiang_gold_hook','terminals','clear_terminals','middle','closed','ka2'])
def test_new_manual_modes_are_recognized(mode):
    suit=0 if mode.startswith('clear_') else None
    r=apply(body('11223344556677万',mode,suit))
    assert '人工路线无效' not in str(r)
    assert r['analysis']['manual_plan']['mode']==mode

def test_gold_hook_accepts_legal_pung_and_keeps_last_singleton_live():
    b=body('11万23筒','gold_hook',melds=[{'type':'peng','tiles':[C.V.tile(t)]*3,'from_who':1} for t in (2,3,4)],
      available=['peng','guo'],is_my_turn=False,pending_tile=C.V.tile(0),pending_actions=['peng','guo'])
    r=M.apply_manual_plan(b,{'action_type':'guo'})
    assert r['action_type']=='peng'
    assert r['analysis']['manual_plan']['mode']=='gold_hook'

def test_dragon_pairs_preserves_four_in_hand_and_blocks_kong():
    b=body('11112233445567万','dragon_pairs',available=['discard','gang'])
    r=apply(b);assert r['action_type']=='discard' and r['tile_label']!='Tile(wan,1)'
    assert r['analysis']['an_gang_candidates']==[]

def test_target_in_declared_lack_is_blocked_and_win_stays_human_proposal():
    b=body('123456789万12345筒','straight',2)
    r=apply(b);assert r['action_type']=='wait' and r['analysis']['manual_plan']['status']=='blocked'
    r=M.apply_manual_plan(b,{'action_type':'hu'})
    assert r['action_type']=='hu'

def test_straight_impossible_after_two_pungs_is_explained():
    melds=[{'type':'peng','tiles':[C.V.tile(t)]*3,'from_who':1} for t in (9,10)]
    r=apply(body('12345678万','straight',0,melds=melds))
    assert r['action_type']=='wait' and r['analysis']['manual_plan']['status']=='blocked'

def test_all_manual_targets_appear_in_ui_catalog():
    import manual_targets as T
    import native_manual_control as UI
    modes={mode for _,mode,_ in UI._ROUTES}
    assert set(T.CONFIG)<=modes
    session=UI.ManualControl()
    for _,mode,suit in UI._ROUTES:
        session.set_plan(mode,suit)
        assert session.snapshot()['plan']['mode']==mode
        assert session.snapshot()['plan']['suit']==suit

@pytest.mark.parametrize('mode',['dragon_pairs','clear_pairs','clear_dragon_pairs','triplets','clear_triplets',
 'gold_hook','clear_gold_hook','jiang_triplets','jiang_pairs','jiang_gold_hook','straight','clear_straight',
 'terminals','clear_terminals','middle','closed','ka2'])
def test_new_routes_opening_uses_legal_exchange_and_dingque(mode):
    import manual_targets as T
    suit=0 if T.CONFIG[mode][2] else None
    for menu in (['huanpai'],['dingque']):
        b=body('123456789万12345筒',mode,suit,available=menu,dingque_suit=None)
        base={'action_type':'huanpai'} if menu==['huanpai'] else {'action_type':'dingquetiao'}
        r=M.apply_manual_plan(b,base)
        if menu==['huanpai']:
            assert r['action_type']=='huanpai'
            codes=[M._label_code(t) for t in r['huanpai_tiles']]
            assert len(codes)==3 and len({c//9 for c in codes})==1
        else:
            assert r['action_type'].startswith('dingque')
            if suit is not None:assert r['suit']!=suit
            if mode=='ka2':assert r['suit']!=2

def test_gold_hook_does_not_keep_a_dead_single_wait():
    melds=[{'type':'peng','tiles':[C.V.tile(t)]*3,'from_who':1} for t in (2,3,4,5)]
    b=body('12万','gold_hook',melds=melds,river=[C.V.tile(t) for t in [0]*3+[1]*3])
    r=apply(b)
    assert r['action_type']=='discard' and r['analysis']['waits']=={}
    assert '无活口' in r['analysis']['manual_wait_warning']

def test_gold_hook_keeps_core_approved_ming_kong_before_pung():
    melds=[{'type':'peng','tiles':[C.V.tile(t)]*3,'from_who':1} for t in (2,3,4)]
    b=body('111万2筒','gold_hook',melds=melds,available=['gang','peng','guo'],
      is_my_turn=False,pending_tile=C.V.tile(0),pending_actions=['gang','peng','guo'])
    response={'action_type':'gang','tile_label':C.label_of(0),'gang_kind':'ming'}
    r=M.apply_manual_plan(b,response)
    assert r['action_type']=='gang' and r['gang_kind']=='ming'

@pytest.mark.parametrize('mode',['closed','middle','ka2'])
def test_room_explicitly_disabled_bonus_is_explained(mode):
    options={'byKaErTiao':0} if mode=='ka2' else {'byMenQingZhongZhang':0}
    r=apply(body('123456789万12345筒',mode,room_options=options))
    assert r['action_type']=='wait' and '房间已明确关闭' in r['reason']

@pytest.mark.parametrize('mode',['gold_hook','straight','dragon_pairs','terminals','middle','closed'])
def test_extended_routes_obey_per_seat_lack_before_target(mode):
    b=body('1122334455667万1条',mode,0 if mode=='straight' else None,
           dingque_suit=None,dingque_suits={'0':2})
    r=apply(b)
    assert r['action_type']=='discard' and r['tile_label']=='Tile(tiao,1)'

def test_concealed_kong_retains_closed_but_not_pairs():
    melds=[{'type':'gang','gang_kind':'an','tiles':[C.V.tile(8)]*4,'from_who':0}]
    b=body('11223344556万','closed',melds=melds)
    assert apply(b)['action_type']=='discard'
    b['manual_plan']['mode']='dragon_pairs'
    r=apply(b)
    assert r['action_type']=='wait' and '副露' in r['reason']


@pytest.mark.parametrize('mode,suit,option', [
    ('straight', 0, 'byYiTiaoLong'), ('clear_straight', 0, 'byYiTiaoLong'),
    ('terminals', None, 'byYaoJiuJiangDui'), ('clear_terminals', 0, 'byYaoJiuJiangDui'),
    ('jiang_triplets', None, 'byYaoJiuJiangDui'), ('jiang_pairs', None, 'byYaoJiuJiangDui'),
    ('jiang_gold_hook', None, 'byYaoJiuJiangDui'), ('jiang_gold_hook', None, 'byJinGouDiao'),
    ('gold_hook', None, 'byJinGouDiao'), ('clear_gold_hook', 0, 'byJinGouDiao'),
])
def test_disabled_room_patterns_block_manual_route_at_opening_and_discard(mode, suit, option):
    for menu in (['huanpai'], ['dingque'], ['discard']):
        b = body('123456789万12345筒', mode, suit, available=menu, room_options={option: 0})
        if menu != ['discard']:
            b['state']['dingque_suit'] = None
        r = apply(b)
        assert r['action_type'] == 'wait'
        assert r['analysis']['manual_plan']['status'] == 'blocked'
        assert '房间已明确关闭' in r['reason']
    r = M.apply_manual_plan(b, {'action_type': 'hu'})
    assert r['action_type'] == 'hu' and r['analysis']['manual_plan']['status'] == 'blocked'


def test_explicit_supplementary_kong_blocks_closed_target():
    melds = [dict(type='gang', gang_kind='bu', tiles=[C.V.tile(8)]*4, from_who=0)]
    r = apply(body('11223344556万', 'closed', melds=melds))
    assert r['action_type'] == 'wait' and '门清路线无法完成' in r['reason']

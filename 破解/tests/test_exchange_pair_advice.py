from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
from live_advice import exchange_pair_advice as advice


@pytest.fixture(scope='module')
def positive():
    from training.recorded_native_profile import CONTROLS
    path=ROOT/'diagnostics/20261119-exchange-return/after-receipt/independent/009.json'
    case=json.loads(path.read_text('utf8'))
    game=case['arms']['native']
    cards=game['exchange']['dealt'][game['hero']]
    with (ROOT/'srv/decide_log/decide_20261118.jsonl').open(encoding='utf8') as rows:
        rules=next(json.loads(line)['body']['state']['room_options'] for n,line in enumerate(rows,1) if n==2340)
    body=dict(deepcopy(CONTROLS),state=dict(hand=[dict(suit=t//9,rank=t%9+1) for t in cards],
        my_index=game['hero'],game_over=False,room_options=rules,river=[],discards={},melds=[],
        opponent_melds={},won_players=[],dingque_suit=None,dingque_suits={}),available=['huanpai'])
    response=dict(action_type='huanpai',huanpai_tiles=['Tile(tong,2)','Tile(tong,7)','Tile(tong,7)'],
        tile_label='Tile(tong,2)',analysis={'explanation':'原生换三张说明'},decision_id='original')
    return body,response


@pytest.fixture
def example(positive,monkeypatch):
    import decider
    import decision_value
    import room_rules
    from live_advice.evening_room_scoring import make_adapter
    adapter=make_adapter(getattr(room_rules,'legacy',room_rules))
    monkeypatch.setattr(decider,'RR',adapter)
    monkeypatch.setattr(decision_value,'RR',adapter)
    monkeypatch.setitem(sys.modules,'room_rules',adapter)
    return deepcopy(positive)


def test_positive_preserves_executable_fields_and_never_reuses_mutable_response(example):
    body,original=example
    before=deepcopy(original)
    actual=advice.review(body,original)
    assert {k:v for k,v in actual.items() if k!='analysis'}=={k:v for k,v in original.items() if k!='analysis'}
    assert original==before
    note=actual['analysis']['exchange_pair_preview']
    assert note==advice.exchange_preview(body)
    assert note['estimated_extra_acquisitions']==.375
    assert note['native_tiles']==['2筒','7筒','7筒']
    assert note['alternative_tiles']==['5条','8条','9条']
    assert note['preserved_groups']==['7筒对子'] and note['execution_authorized'] is False
    assert '1024副独立模拟中有89手改换，整批折算每29手比原换法少6.68分' in note['display_text']
    assert not set(note)&{'action_type','tile_label','huanpai_tiles'}
    assert actual['analysis']['explanation']==note['display_text']+'\n原生换三张说明'
    assert advice.review(body,actual)==actual
    note['alternative_tiles'].clear()
    assert len(advice.exchange_preview(body)['alternative_tiles'])==3
    body['state'].update(allies_hands={'ignored':'private'},wall=[1,2,3],future_score=999)
    assert advice.exchange_preview(body)['estimated_extra_acquisitions']==.375


@pytest.mark.parametrize('case', ['not_exchange','unknown_rules','manual_route','cooperation','malformed_menu',
    'invalid_seat','already_playing','already_declared','invalid_card','fifth_copy','wrong_size','ended','level2'])
def test_unsupported_request_does_not_add_advice(example,case):
    body,reply=example
    s=body['state']
    if case=='not_exchange': body['available']=['discard']
    elif case=='unknown_rules': s['room_options']={}
    elif case=='manual_route': body['manual_plan']['mode']='seven_pairs'
    elif case=='cooperation': body['coop_huanpai']=True
    elif case=='malformed_menu': body['available']=['huanpai','discard']
    elif case=='invalid_seat': s['my_index']=True
    elif case=='already_playing': s['river'].append(dict(suit=0,rank=1))
    elif case=='already_declared': s['dingque_suits']={'1':2}
    elif case=='invalid_card': s['hand'][0]['rank']=15
    elif case=='fifth_copy': s['hand'][:5]=[dict(suit=1,rank=6)]*5
    elif case=='wrong_size': s['hand']=s['hand'][:12]
    elif case=='ended': s['game_over']=True
    elif case=='level2': body['big_hand']['level']=2
    assert advice.exchange_preview(body) is None
    assert advice.review(body,reply) is reply


@pytest.mark.parametrize('kind', ['wrong_action','wrong_tiles','absent_tiles','wrong_label','mixed_suits','unavailable'])
def test_invalid_original_and_missing_model_stay_native(example,kind,monkeypatch):
    body,reply=example
    if kind=='wrong_action': reply['action_type']='wait'
    elif kind=='wrong_tiles': reply['huanpai_tiles']=['Tile(tong,7)']*3
    elif kind=='absent_tiles': reply.pop('huanpai_tiles')
    elif kind=='wrong_label': reply['tile_label']='Tile(wan,1)'
    elif kind=='mixed_suits': reply['huanpai_tiles'][1]='Tile(tiao,9)'
    elif kind=='unavailable': monkeypatch.setattr(advice,'available',lambda:False)
    assert advice.review(body,reply) is reply


def test_copied_model_corruption_disables_model(tmp_path,monkeypatch):
    with monkeypatch.context() as patch:
        path=tmp_path/'receipt-bank.json'
        path.write_bytes(advice.MODEL.read_bytes()+b' ')
        patch.setattr(advice,'MODEL',path)
        advice._bank.cache_clear()
        assert not advice.available()
    advice._bank.cache_clear()
    assert advice.available()

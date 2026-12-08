import copy
from types import SimpleNamespace

from live_advice import study_advice as study


def test_locked_study_dependencies_are_usable():
    compare, encode, release, payout = study._ready_estimator()
    assert callable(compare) and callable(encode) and len(release) == 15
    assert payout['label'] == 'simulated_immediate_ron_and_call_transfer_base1_cap32'
    _, keys, fitted, _ = study._route_estimator()
    assert len(keys) == len(fitted)
    assert 0 < study._stock_estimator()[2] < 1
    _, payer = study.payer_forecast()
    assert payer['train'] == 1290


def test_ready_preview_preserves_discard_and_other_analysis(monkeypatch):
    body = dict(available=['discard'], manual_plan={'mode':'auto'}, big_hand={'level':2})
    response = dict(action_type='discard',tile_label='Tile(wan,1)',
                    analysis=dict(shanten=0,explanation='原建议'))
    before = copy.deepcopy(response)
    monkeypatch.setattr(study,'_ready',lambda *args: dict(alternative='Tile(wan,2)',display_text='换听备选'))
    monkeypatch.setattr(study,'_stock',lambda *args: dict(tiles={},display_text='听张校准备查'))
    result = study.annotate(body,response,SimpleNamespace())
    assert response == before
    assert result['action_type'] == response['action_type'] and result['tile_label'] == response['tile_label']
    assert result['analysis']['study_comparisons']['automatic_override'] is False
    assert result['analysis']['explanation'] == '换听备选\n听张校准备查\n原建议'
    assert study.annotate(dict(body,big_hand={'level':1}),response,None) is response
    assert study.annotate(dict(body,manual_plan={'mode':'triplets'}),response,None) is response

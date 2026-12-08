from copy import deepcopy

import pytest

from live_advice import room_rule_sync_advice
from training.net_environment import NATIVE_OPTIONS


@pytest.mark.parametrize('action', ['hu', 'zimo', 'discard', 'wait'])
def test_empty_rules_show_missing_config_and_keep_the_action(action):
    message = '胡／过收益模型待适配，房规差异为by2FenQiHu、byBiHuAtFourCard、byCaGua。'
    response = dict(action_type=action, tile_label='Tile(wan,1)', analysis=dict(
        win_cash_status=dict(enabled=False,reason_code='rule_mismatch',message=message,
                             human_confirmation_required=True),
        explanation='上一段说明\n'+message+'\n\n实际牌面说明'))
    before=deepcopy(response)
    result=room_rule_sync_advice.review(dict(state=dict(room_options={})),response)
    assert response==before
    assert {k:v for k,v in result.items() if k!='analysis'}=={k:v for k,v in response.items() if k!='analysis'}
    analysis=result['analysis']
    assert analysis['win_cash_status']['reason_code']=='room_rules_missing'
    assert 'by2FenQiHu' not in analysis['explanation'] and '实际牌面说明' in analysis['explanation']
    assert ('未收到完整房规' in analysis['explanation']) == (action in ('hu','zimo'))


def test_nonempty_room_options_keep_the_original_mismatch_report():
    response=dict(analysis=dict(win_cash_status=dict(reason_code='rule_mismatch',message='配置不同')))
    assert room_rule_sync_advice.review(dict(state=dict(room_options={'byKaXinWu':0})),response) is response


def test_verified_four_tile_rule_is_described_without_enabling_cash_model():
    details=dict(rules={'byBiHuAtFourCard': {'expected':0,'actual':1}})
    old='胡／过收益模型待适配，房规差异为byBiHuAtFourCard。'
    body=dict(state=dict(room_options={'byBiHuAtFourCard':1}),available=['hu','pass'])
    response=dict(action_type='hu',analysis=dict(explanation=old+'\n剩余张数说明',win_cash_status=dict(
        reason_code='rule_mismatch', enabled=False, message=old, differences=details)))
    result=room_rule_sync_advice.review(body,response)
    assert result['action_type']=='hu'
    status=result['analysis']['win_cash_status']
    assert not status['enabled'] and status['differences']==details
    assert status['reason_code']=='mandatory_hu_rule_mismatch'
    assert '最后 4 张有胡必胡' in result['analysis']['explanation']
    assert 'byBiHuAtFourCard' not in result['analysis']['explanation']


def test_observed_voice_metadata_variant_uses_exact_legacy_playing_rules():
    options={k:v for k,v in NATIVE_OPTIONS.items() if k not in ('byIsDaiKai','byIsYuYin')}
    options['bIsYuYinKG']=0
    source=dict(ruleset='sichuan',state=dict(room_options=options))
    original=deepcopy(source)
    result=room_rule_sync_advice.normalize(source)
    assert result['state']['room_options']==NATIVE_OPTIONS and source==original
    for changed in ({'byBiHuAtFourCard':1},{'byFengDing':4},{'unrecognized_option':1},{'bIsYuYinKG':1}):
        bad=dict(source,state=dict(room_options=dict(options,**changed)))
        assert room_rule_sync_advice.normalize(bad) is bad

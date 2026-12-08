import json
from unittest.mock import MagicMock, patch

from native_ui import native_local_advice as advice


def test_native_wait_or_rejection_remains_authoritative():
    with patch.object(advice, 'HTTPConnection') as connect:
        for result in (None, {'action_type':'wait'}, {'error':'denied','action_type':'discard'},
                       {'status_code':403,'action_type':'peng'}, {'ok':0,'action_type':'hu'}):
            assert advice.after_native(result, {'state':{}}, 1) is result
        connect.assert_not_called()


def test_actionable_decision_gets_local_policy_without_credentials():
    c = MagicMock()
    r = c.getresponse.return_value
    r.status = 200
    r.read.return_value = b'{"action_type":"discard","tile_label":"Tile(tong,2)"}'
    body = dict(state={'hand':[]},ruleset='sichuan',manual_plan={'mode':'auto'},
                token='sentinel',device_id='sentinel',available=['discard'])
    with patch.object(advice, 'HTTPConnection', return_value=c) as connect:
        assert advice.after_native({'action_type':'discard'},body,1)['tile_label'] == 'Tile(tong,2)'
    connect.assert_called_once_with('127.0.0.1',8102,timeout=1)
    args, kwargs = c.request.call_args
    assert args == ('POST','/decide_state')
    assert set(json.loads(kwargs['body'])) == {'state','ruleset','manual_plan','available'}
    assert kwargs['headers'] == {'Content-Type':'application/json'}
    c.close.assert_called_once()


def test_local_cold_decisions_can_use_the_available_time_and_keep_manual_setting():
    c = MagicMock()
    c.getresponse.return_value.status = 504
    source = {'action_type':'discard'}
    with patch.object(advice, 'HTTPConnection', return_value=c) as connect:
        assert advice.after_native(source, {'auto_play':False}, 5) is source
    connect.assert_called_once_with('127.0.0.1', 8102, timeout=4.)
    assert json.loads(c.request.call_args.kwargs['body']) == {'auto_play':False}

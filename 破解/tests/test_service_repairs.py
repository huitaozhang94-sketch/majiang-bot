import io
import json
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'srv'))
from license_server import Handler


class ServiceRepairs(unittest.TestCase):
    def handler(self, payload=b'{}'):
        h = object.__new__(Handler)
        h.headers = {'Content-Length': str(len(payload))}
        h.rfile = io.BytesIO(payload)
        return h

    def test_malformed_json_is_rejected(self):
        with self.assertRaises(ValueError):
            self.handler(b'{broken')._body()

    def test_non_object_json_is_rejected(self):
        with self.assertRaises(ValueError):
            self.handler(b'[]')._body()

    def test_disconnect_during_response_is_normal(self):
        h = self.handler()
        h.send_response = Mock()
        h.send_header = Mock()
        h.end_headers = Mock()
        h.wfile = Mock()
        h.wfile.write.side_effect = ConnectionAbortedError('client disconnected')
        h._send({'ok': 1})
        self.assertTrue(h.close_connection)

    def test_decision_log_contains_actual_response_and_revision(self):
        h = self.handler()
        h._send = Mock()
        body = {'state': {'hand': []}, 'available': []}
        with tempfile.TemporaryDirectory() as directory, \
             patch('license_server.TRACE_DIR', directory, create=True), \
             patch('decider.decide_state', return_value={'action_type': 'wait'}):
            h.handle_decide_state(body)
            files = list(Path(directory).glob('*.jsonl'))
            self.assertEqual(len(files), 1)
            record = json.loads(files[0].read_text(encoding='utf-8'))
            self.assertEqual(record['body'], body)
            self.assertEqual(record['response'], h._send.call_args.args[0])
            self.assertTrue(record['revision'])
            self.assertGreaterEqual(record['duration_ms'], 0)

    def test_decision_exception_waits_and_is_logged_as_diagnostic(self):
        h = self.handler()
        h._send = Mock()
        body = {'state': {}, 'diagnostic': True}
        with tempfile.TemporaryDirectory() as directory, \
             patch('license_server.TRACE_DIR', directory), \
             patch('decider.decide_state', side_effect=ValueError('bad snapshot')), \
             patch('traceback.print_exc'):
            h.handle_decide_state(body)
            response = h._send.call_args.args[0]
            self.assertEqual(response['action_type'], 'wait')
            record = json.loads(next(Path(directory).glob('*.jsonl')).read_text(encoding='utf-8'))
            self.assertEqual(record['response'], response)
            self.assertEqual(record['kind'], 'diagnostic')

    def test_unsupported_vision_request_waits_without_clicking_pass(self):
        h = self.handler()
        h._send = Mock()
        h.handle_decide({})
        self.assertEqual(h._send.call_args.args[0]['action_type'], 'wait')


if __name__ == '__main__':
    unittest.main()

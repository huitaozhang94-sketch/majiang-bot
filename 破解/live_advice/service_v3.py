"""Native service with the verified evening scoring dependency installed first."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine'), str(ROOT)]

from live_advice.evening_room_scoring import install as install_scoring

SCORING = install_scoring()
import license_server as server
import decider


def install():
    folder = ROOT / 'artifacts/evening-corrections-v1'
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
    for name, expected in manifest['files'].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError('source mismatch: ' + name)
    model = json.loads((folder / 'model.json').read_text(encoding='utf8'))
    from live_advice.adapter_v2 import ManualCashAdvice
    adapter = ManualCashAdvice(decider.decide_state, model, manifest['producer_source'], decider)
    decider.decide_state = adapter
    server.REVISION += '+evening-' + manifest['release_revision']
    status = {
        'enabled': True,
        'revision': manifest['release_revision'],
        'scope': '完整房规匹配与人工确认继续生效，今晚清对番值已适配',
        'paired_net_improvement': 17,
        'validation_games': 256,
        'absolute_goal_met': False,
        'evening_cash_model_validated': False,
        'human_confirmation_required': True,
    }
    previous = server.Handler.do_GET

    def health(handler):
        if server.urlparse(handler.path).path in ('/health', '/'):
            current = dict(status, live_applicability=adapter.status_snapshot())
            handler._send({
                'ok': 1, 'status': 'healthy', 'revision': server.REVISION,
                'manual_win_cash_advice': current,
                'evening_room_scoring': {
                    'enabled': True,
                    'version': SCORING.version,
                    'observed_reference_room': '511135',
                    'scope': 'complete_options_across_rooms',
                    'options_sha256': '36eb184e72028ddfd7b1e864bd62757b613d84a70d43c2f40d3aba5170b751e3',
                    'clear_duidui_multiplier': 16,
                    'source': SCORING.source_metadata(),
                },
            })
        else:
            previous(handler)

    server.Handler.do_GET = health
    return status


if __name__ == '__main__':
    print(json.dumps({'manual_win_cash_advice': install()}, ensure_ascii=False), flush=True)
    server.main()

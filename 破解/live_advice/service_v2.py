"""Native service with the versioned, observable manual cash-advice adapter."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine'), str(ROOT)]
import license_server as server
import decider


def install():
    folder = ROOT / 'artifacts/manual-ron-advice-v2'
    status = {'enabled': False, 'automatic_actions_changed': False}
    adapter = None
    try:
        manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
        for name, expected in manifest['files'].items():
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
                raise ValueError('source mismatch: ' + name)
        model = json.loads((folder / 'model.json').read_text(encoding='utf8'))
        from live_advice.adapter_v2 import ManualCashAdvice
        adapter = ManualCashAdvice(decider.decide_state, model, manifest['producer_source'], decider)
        decider.decide_state = adapter
        server.REVISION += '+cash-' + manifest['release_revision']
        status.update(
            enabled=True,
            revision=manifest['release_revision'],
            scope='按完整房规匹配；设置1/0.6/6；人工确认胡牌；从开局记录首次接炮机会',
            paired_net_improvement=17,
            validation_games=256,
            absolute_goal_met=False,
            adaptation_only=True,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        status['reason'] = str(error)
    previous = server.Handler.do_GET

    def health(handler):
        if server.urlparse(handler.path).path in ('/health', '/'):
            current = dict(status)
            if adapter is not None:
                current['live_applicability'] = adapter.status_snapshot()
            handler._send({'ok': 1, 'status': 'healthy', 'revision': server.REVISION,
                           'manual_win_cash_advice': current})
        else:
            previous(handler)

    server.Handler.do_GET = health
    return status


if __name__ == '__main__':
    print(json.dumps({'manual_win_cash_advice': install()}, ensure_ascii=False), flush=True)
    server.main()

"""Read archived requests; validate responses without contacting the live game."""
import collections
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'srv'))
import decider as C


def main():
    counts = collections.Counter()
    issues = []
    started = time.monotonic()
    rows = [json.loads(line) for line in (ROOT / 'srv/decide_log/decide_20261112.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    for i, record in enumerate(rows, 1):
        body = record['body']
        state = body.get('state') or {}
        try:
            response = C.decide_state(body)
            action = response['action_type']
            counts[action] += 1
            hand = C.hand_from_state(state)
            if action == 'discard':
                labels = {C.label_of(c): c for c in hand}
                code = labels[response['tile_label']]
                dq = state.get('dingque_suit')
                if dq in (0, 1, 2) and any(c // 9 == dq for c in hand):
                    assert code // 9 == dq, 'discard violates dingque'
                an = response['analysis']
                assert all(0 < n <= 4 for n in an['waits'].values()), 'invalid live wait count'
                risk = an['tile_analysis'][response['tile_label']]['deal_in_risk']
                assert 0 <= risk <= 1, 'invalid risk score'
                if 'danger' in an:
                    assert abs(risk - an['danger'][response['tile_label']]) < .011, 'risk field mismatch'
            if action == 'huanpai':
                tiles = response['huanpai_tiles']
                assert len(tiles) == 3 and len({t.split(',')[0] for t in tiles}) == 1, 'invalid exchange'
            if action in ('hu', 'zimo'):
                assert C._hu_suits_ok(hand, state), 'win violates dingque or suit count'
        except Exception as exc:
            issues.append({'row': i, 'error': repr(exc)})
        if i % 200 == 0:
            print(f'{i}/{len(rows)} checked', flush=True)
    result = {'records': len(rows), 'actions': dict(counts), 'issues': issues,
              'elapsed_seconds': round(time.monotonic() - started, 2)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return bool(issues)


if __name__ == '__main__':
    raise SystemExit(main())

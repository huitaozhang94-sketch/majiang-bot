"""Replay the 59 captured game requests offline; never controls the live client."""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'srv'))
import decider as C
import mj_engine as E


def main():
    source = ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl'
    records = [json.loads(line) for line in source.read_text(encoding='utf-8').splitlines()]
    assert len(records) == 60, 'The frozen evidence file changed'
    assert records[-1]['ts'].endswith('00:08:21'), 'Last record is the documented synthetic probe'
    results = []
    for number, record in enumerate(records[:59], 1):
        body = record['body']
        state = body['state']
        hand = C.hand_from_state(state)
        melds = C.meld_k_from_state(state)
        response = C.decide_state(body)
        action = response['action_type']
        if action == 'discard':
            assert len(hand) + 3 * melds == 14
            assert state.get('is_my_turn') is not False
            code = next(c for c in hand if C.label_of(c) == response['tile_label'])
            dq = state.get('dingque_suit')
            assert not any(c // 9 == dq for c in hand) or code // 9 == dq
        if action in ('hu', 'zimo'):
            offer, _ = C._offered_tile(state, set(body.get('available', [])), hand, melds)
            complete = hand + [offer] if action == 'hu' and len(hand) + 3 * melds == 13 else hand
            assert C._hu_suits_ok(complete, state)
            assert E.is_hu(complete, melds)
        results.append({'row': number, 'ts': record['ts'], 'response': response})
    result = {'source': str(source), 'game_records': 59, 'excluded_synthetic_rows': [60],
              'actions': dict(Counter(row['response']['action_type'] for row in results)),
              'results': results}
    target = source.parent / 'repaired_replay.json'
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'results'}, ensure_ascii=False))
    for row in results:
        if row['row'] in (5, 6, 10, 13, 18, 24, 34, 49, 59):
            r = row['response']
            print(row['row'], row['ts'], r['action_type'], r.get('tile_label', ''), r.get('reason', ''))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

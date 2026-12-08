"""Compare frozen pre-change real discard decisions; not a win-rate benchmark."""
import copy
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C


def main():
    out = ROOT / 'diagnostics/20261113-two-draw'
    rows = json.loads((out / 'baseline.json').read_text(encoding='utf8'))
    status = Counter(); changes = []; runs = []; durations = []; errors = []
    for row in rows:
        body = copy.deepcopy(row['body'])
        started = time.perf_counter()
        result = C.decide_state(body)
        elapsed = (time.perf_counter() - started) * 1000
        durations.append(elapsed)
        old = row['baseline']
        search = result['analysis'].get('continuation_search') or {}
        status[search.get('status', 'forced')] += 1
        label = result['tile_label']
        assert body == row['body']
        assert label in {C.label_of(c) for c in C.hand_from_state(body['state'])}
        if search.get('complete'):
            assert set(search['candidates']) == {c['tile'] for c in result['analysis']['decision_candidates']}
            for m in search['candidates'].values():
                assert 0 <= m['self_draw_chance'] <= 1
            if search['changed']:
                old_m = search['candidates'][search['baseline']]
                new_m = search['candidates'][label]
                assert new_m['self_draw_chance'] > old_m['self_draw_chance']
                assert new_m['fan_value'] >= old_m['fan_value'] - 1e-12
                options = {c['tile']: c for c in result['analysis']['decision_candidates']}
                assert options[label]['live_outs'] >= options[search['baseline']]['live_outs']
                assert options[label]['relative_risk'] <= options[search['baseline']]['relative_risk']
                assert search['loss_pressure'][label] <= search['loss_pressure'][search['baseline']]
        run = {k: row[k] for k in ('file', 'row', 'ts')}
        run.update(elapsed_ms=round(elapsed, 3), old=old['tile_label'], new=label,
                   analysis=result['analysis'])
        runs.append(run)
        if label != old['tile_label']:
            changes.append(run)
    durations.sort()
    pct = lambda p: round(durations[min(len(durations)-1, int(len(durations)*p))], 3)
    report = {'states': len(rows), 'status': dict(status), 'changes': changes,
              'latency_ms': {'p50': pct(.5), 'p95': pct(.95), 'p99': pct(.99), 'max': max(durations)},
              'claim': 'same-input comparison, not an outcome/win-rate experiment'}
    (out / 'comparison.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    (out / 'all_decisions.json').write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: v for k, v in report.items() if k != 'changes'}, ensure_ascii=False))
    for r in changes:
        print(json.dumps({k: r[k] for k in ('ts', 'row', 'old', 'new')}, ensure_ascii=False))


if __name__ == '__main__':
    main()

"""Offline actual-state audit: legality, actual-response changes and latency.

No simulation of unchanged future draws; no claim of measured game win rate.
"""
import collections
import copy
import json
import sys
import time
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import decision_value as V
import mj_engine as E


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--latest', action='store_true')
    parser.add_argument('--output', default='diagnostics/20261113-strategy')
    args = parser.parse_args()
    out = ROOT / args.output
    out.mkdir(exist_ok=True)
    latest = ROOT / 'diagnostics/20261113_qidui_review/decide_20261113.jsonl'
    if args.latest:
        latest = out / 'decide_20261113.jsonl'
        latest.write_bytes((ROOT / 'srv/decide_log/decide_20261113.jsonl').read_bytes())
    files = [ROOT / 'srv/decide_log/decide_20261112.jsonl',
             latest]
    counts = collections.Counter(); durations = []; errors = []; changes = []; known = 0
    for filename in files:
        for row, line in enumerate(filename.read_text(encoding='utf8').splitlines(), 1):
            record = json.loads(line)
            if record.get('kind') == 'diagnostic' or record.get('body', {}).get('diagnostic'):
                continue
            if filename.name == 'decide_20261113.jsonl' and row in (60, 61):
                continue  # Documented old untagged probes, not actual games.
            body = record['body']; state = body.get('state') or {}
            saved = copy.deepcopy(body)
            start = time.perf_counter()
            try:
                result = C.decide_state(body)
                duration = (time.perf_counter() - start) * 1000
                durations.append(duration)
                assert body == saved, 'decision mutated incoming snapshot'
                action = result['action_type']; counts[action] += 1
                hand = C.hand_from_state(state); mk = C.meld_k_from_state(state)
                if action == 'discard':
                    chances = result['analysis'].get('chance_analysis') or {}
                    assert chances.get('selected') or chances.get('unavailable'), 'chance analysis missing'
                    for option in ('selected', 'alternative'):
                        for key in ('self_draw_chance', 'improvement_chance'):
                            probability = (chances.get(option) or {}).get(key)
                            assert probability is None or 0 <= probability <= 1, 'probability outside [0,1]'
                    assert len(hand) + 3 * mk == 14 and state.get('is_my_turn') is not False
                    code = next(c for c in hand if C.label_of(c) == result['tile_label'])
                    dq = state.get('dingque_suit')
                    assert not any(c // 9 == dq for c in hand) or code // 9 == dq
                    rest = hand.copy(); rest.remove(code)
                    waits = V.live_waits(rest, mk, state, C.visible_counts(state))
                    assert result['analysis']['waits'] == {C.label_of(c): x['count'] for c, x in waits.items()}
                    for x in result['analysis'].get('decision_candidates', []):
                        assert -5 <= x['score'] <= 5, 'score escaped normalized range'
                if action == 'huanpai':
                    selected = result['huanpai_tiles']
                    have = collections.Counter(C.label_of(c) for c in hand)
                    assert len(selected) == 3 and len({x.split(',')[0] for x in selected}) == 1
                    assert not collections.Counter(selected) - have
                if action in ('hu', 'zimo'):
                    offer, _ = C._offered_tile(state, set(body.get('available', [])), hand, mk)
                    full = hand + [offer] if action == 'hu' and len(hand) + 3 * mk == 13 else hand
                    assert E.is_hu(full, mk) and V.legal_suits(full, state)
                previous = record.get('response')
                if previous:
                    known += 1
                    if (previous.get('action_type'), previous.get('tile_label')) != (action, result.get('tile_label')):
                        changes.append({'row': row, 'ts': record['ts'], 'old': previous.get('action_type'),
                                        'old_tile': previous.get('tile_label'), 'new': action,
                                        'new_tile': result.get('tile_label'), 'reason': result.get('reason'),
                                        'route': result.get('analysis', {}).get('route_cn')})
            except Exception as error:
                errors.append({'file': filename.name, 'row': row, 'error': repr(error)})
    durations.sort()
    percentile = lambda p: round(durations[min(len(durations)-1, int(len(durations)*p))], 2)
    result = {'records': sum(counts.values()), 'actions': dict(counts), 'errors': errors,
              'recorded_actual_responses': known, 'changed_actions': changes,
              'latency_ms': {'median': percentile(.5), 'p95': percentile(.95),
                             'p99': percentile(.99), 'max': round(max(durations), 2)},
              'claim': 'fixed-input legality and latency audit; not game win-rate evaluation'}
    (out / 'replay_evaluation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: v for k,v in result.items() if k != 'changed_actions'}, ensure_ascii=False, indent=2))
    print('Changed recorded actions:', len(changes))
    for item in changes:
        if item['row'] in (76, 79, 130):
            print(json.dumps(item, ensure_ascii=False))
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())

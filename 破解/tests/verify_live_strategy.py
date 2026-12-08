"""Tagged local HTTP probes only: never execute actions in the game client."""
import copy
import json
import sys
import time
import argparse
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import mj_engine as E
from license_server import REVISION, TRACE_DIR


def cases():
    first = [json.loads(x) for x in (ROOT / 'diagnostics/20261113_0010/decide_20261113.jsonl').read_text(encoding='utf8').splitlines()]
    second = [json.loads(x) for x in (ROOT / 'diagnostics/20261113_qidui_review/decide_20261113.jsonl').read_text(encoding='utf8').splitlines()]
    expected = {1: ('huanpai', 'Tile(wan,1)'), 5: ('wait', None), 10: ('peng', 'Tile(tong,1)'),
                13: ('discard', 'Tile(tong,5)'), 24: ('peng', 'Tile(tong,5)'),
                34: ('guo', None), 49: ('hu', 'Tile(tong,9)'), 59: ('zimo', None)}
    for n, (action, tile) in expected.items():
        yield 'first_round_%d' % n, copy.deepcopy(first[n - 1]['body']), action, tile
    for n, action, tile in ((76, 'discard', 'Tile(tong,6)'), (79, 'discard', 'Tile(tong,6)'), (130, 'guo', None)):
        yield 'seven_pairs_%d' % n, copy.deepcopy(second[n - 1]['body']), action, tile
    tile = lambda c: {'suit': c // 9, 'rank': c % 9 + 1}
    base = {'hand': [tile(c) for c in E.parse_hand('1234569999万1235筒')],
            'melds': [], 'river': [], 'dingque_suit': 2, 'is_my_turn': True,
            'my_index': 0, 'remaining_tiles': 30}
    yield 'safe_concealed_kong', {'state': copy.deepcopy(base), 'available': ['gang', 'pass']}, 'gang', 'Tile(wan,9)'
    base['river'] = [tile(13)] * 3
    yield 'dead_wait_kong', {'state': copy.deepcopy(base), 'available': ['gang', 'pass']}, 'guo', None
    for remain, action in ((1, 'peng'), (30, 'guo')):
        s = dict(base, hand=[tile(c) for c in E.parse_hand('111223344万2259筒')],
                 river=[tile(10)], pending_tile=tile(10), remaining_tiles=remain, is_my_turn=False)
        yield 'five_pairs_pung_remaining_%d' % remain, {'state': s, 'available': ['peng', 'pass']}, action, 'Tile(tong,2)' if action == 'peng' else None
    latest = [json.loads(x) for x in (ROOT / 'diagnostics/20261113-live-0108/decisions.jsonl').read_text(encoding='utf8').splitlines()]
    get_body = lambda at: copy.deepcopy(next(r['body'] for r in latest if r['ts'].endswith(at)))
    yield 'flush_opportunity', get_body('01:09:34'), 'discard', 'Tile(tiao,1)'
    yield 'flush_route_010939', get_body('01:09:39'), 'discard', 'Tile(tiao,1)'
    yield 'ready_risk', get_body('01:10:15'), 'discard', 'Tile(tiao,2)'
    late = get_body('01:09:34'); late['state']['remaining_tiles'] = 12
    yield 'late_ready_retained', late, 'discard', 'Tile(wan,1)'
    empty_wall = copy.deepcopy(late)
    empty_wall['state']['remaining_tiles'] = 0
    yield 'zero_own_draw_chance', empty_wall, 'discard', 'Tile(wan,1)'
    yield 'dingque_still_forced', get_body('01:10:08'), 'discard', 'Tile(tong,5)'
    unknown = dict(base, hand=[tile(c) for c in E.parse_hand('112233445566万1筒')],
                   river=[], is_my_turn=False, pending_tile=None)
    yield 'missing_offer_stays_wait', {'state': copy.deepcopy(unknown), 'available': ['peng', 'pass']}, 'wait', None
    yield 'unknown_tang_stays_wait', {'state': copy.deepcopy(unknown), 'available': ['tang', 'pass']}, 'wait', None
    same_shanten = json.loads((ROOT / 'diagnostics/20261113-live-0121/first_auto_discard_2tong.json').read_text(encoding='utf8'))
    yield 'same_shanten_flush', copy.deepcopy(same_shanten['record']['body']), 'discard', 'Tile(tiao,8)'
    actual = json.loads((ROOT / 'srv/decide_log/decide_20261113.jsonl').read_text(encoding='utf8').splitlines()[490])['body']
    yield 'forced_actual_013517', copy.deepcopy(actual), 'discard', 'Tile(tiao,8)'
    danger = copy.deepcopy(actual)
    st = danger['state']
    st.update(remaining_tiles=8, turn_counts={str(i): 12 for i in range(4)},
              opponent_melds={'0': [{'type': 'peng', 'tiles': [{'suit': 2, 'rank': r}] * 3,
                                    'from_who': 2} for r in (1, 5, 9)]},
              river=[{'suit': 2, 'rank': 4}], discards={'0': [{'suit': 2, 'rank': 4}]})
    yield 'forced_high_threat_public', danger, 'discard', 'Tile(tiao,4)'
    previous_day = ROOT / 'srv/decide_log/decide_20261112.jsonl'
    search_case = json.loads(previous_day.read_text(encoding='utf8').splitlines()[359])
    assert search_case['ts'] == '2026-11-12 18:21:56'
    yield 'two_draw_real_182156', copy.deepcopy(search_case['body']), 'discard', 'Tile(tong,7)'
    enabled = copy.deepcopy(search_case['body']); enabled['use_rl'] = True
    yield 'rl_without_certified_model', enabled, 'discard', 'Tile(tong,7)'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--output', default='diagnostics/20261113-strategy')
    args = parser.parse_args()
    offline = args.offline
    health = None
    if not offline:
        with urlopen('http://127.0.0.1:8100/health', timeout=5) as response:
            health = json.load(response)
        assert health['revision'] == REVISION, 'Live service has not loaded the current source'
    results = []
    for name, body, action, tile in cases():
        body.update(diagnostic=True, diagnostic_case='strategy_' + name)
        started = time.perf_counter()
        if offline:
            result = C.decide_state(body)
        else:
            request = Request('http://127.0.0.1:8100/decide_state',
                              data=json.dumps(body).encode('utf8'),
                              headers={'Content-Type': 'application/json'})
            with urlopen(request, timeout=5) as response:
                result = json.load(response)
        elapsed = round((time.perf_counter() - started) * 1000, 3)
        assert result['action_type'] == action, (name, result)
        explanation = result.get('analysis', {}).get('explanation')
        assert isinstance(explanation, str) and explanation.strip(), (name, result)
        assert 'Tile(' not in explanation, (name, explanation)
        if action == 'discard':
            assert result['analysis'].get('chance_analysis', {}).get('selected'), (name, result)
            assert '机会：' in explanation, (name, explanation)
        if name == 'two_draw_real_182156':
            search = result['analysis']['continuation_search']
            assert search['complete'] and len(search['candidates']) == 4
            selected = search['candidates'][result['tile_label']]['self_draw_chance']
            assert abs(selected - 80 / (88 * 87)) < 1e-12
            assert '两摸' in explanation and '风险评分也更高' in explanation
        if name == 'rl_without_certified_model':
            assert result['analysis']['rl']['requested'] is True
            assert result['analysis']['rl']['used'] is False
            assert result['analysis']['rl']['state'] == 'fallback'
            assert '暂无通过验证' in explanation
        if name == 'zero_own_draw_chance':
            assert result['analysis']['chance_analysis']['selected']['draw_horizon'] == 0
            assert result['analysis']['chance_analysis']['selected']['self_draw_chance'] == 0
        if tile:
            assert result['tile_label'] == tile, (name, result)
        if name == 'first_round_1':
            assert set(result['huanpai_tiles']) == {'Tile(wan,1)', 'Tile(wan,6)', 'Tile(wan,9)'}
            assert result['exchange_kept'] == ['Tile(wan,3)', 'Tile(wan,4)']
        if name in ('seven_pairs_76', 'seven_pairs_79'):
            assert result['analysis']['route'] == 'QIDUI'
        if name == 'seven_pairs_130':
            assert '七对' in result['reason']
        if name in ('flush_opportunity', 'flush_route_010939', 'same_shanten_flush'):
            assert result['analysis']['value_chase'] and result['analysis']['route'] == 'FLUSH'
            assert not result['analysis']['defensive_escape']
        if name in ('ready_risk', 'late_ready_retained'):
            assert result['analysis']['plan']['route'] == 'FAST'
            assert result['analysis']['plan']['target_fan'] == 1
        if name.startswith('forced_'):
            assert result['analysis']['forced_discard_risk_first'] == (name == 'forced_high_threat_public')
            assert len(result['analysis']['forced_discard_candidates']) == 3
            assert '缺门内比较' in explanation
        results.append({'case': name, 'elapsed_ms': elapsed, 'response': result})
    if offline:
        print(json.dumps({'offline_cases_passed': len(results), 'revision': REVISION}))
        return
    ids = {item['response']['decision_id'] for item in results}
    logged = {}
    for filename in Path(TRACE_DIR).glob('*.jsonl'):
        for line in filename.read_text(encoding='utf8').splitlines():
            record = json.loads(line)
            identifier = record.get('response', {}).get('decision_id')
            if identifier in ids:
                assert record['kind'] == 'diagnostic' and record['revision'] == REVISION
                logged[identifier] = record['response']
    assert len(logged) == len(results)
    assert all(logged[item['response']['decision_id']] == item['response'] for item in results)
    output = {'health': health, 'checks_passed': len(results),
              'response_journal_verified': True, 'results': results}
    destination = ROOT / args.output / 'live_verification.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({'revision': REVISION, 'checks_passed': len(results),
                      'response_journal_verified': True, 'max_ms': max(x['elapsed_ms'] for x in results)}))


if __name__ == '__main__':
    main()

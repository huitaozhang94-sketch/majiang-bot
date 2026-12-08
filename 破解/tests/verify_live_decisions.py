"""Probe localhost decisions only. Does not send actions to the game client."""
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'srv'))
from license_server import REVISION, TRACE_DIR


def main():
    with urlopen('http://127.0.0.1:8100/health', timeout=5) as response:
        health = json.load(response)
    assert health['revision'] == REVISION, 'Live service has not loaded the current source'
    directory = ROOT / 'diagnostics/20261113_0010'
    records = [json.loads(line) for line in (directory / 'decide_20261113.jsonl').read_text(encoding='utf-8').splitlines()]
    expected = {1: ('huanpai', 'Tile(wan,1)'), 5: ('wait', None), 10: ('peng', 'Tile(tong,1)'),
                13: ('discard', 'Tile(tong,5)'), 24: ('peng', 'Tile(tong,5)'),
                34: ('guo', None), 49: ('hu', 'Tile(tong,9)'), 59: ('zimo', None)}
    results = []
    for number, (action, tile) in expected.items():
        body = records[number - 1]['body']
        body['diagnostic'] = True
        body['diagnostic_case'] = 'round_20261113_row_%d' % number
        request = Request('http://127.0.0.1:8100/decide_state',
                          data=json.dumps(body).encode('utf-8'),
                          headers={'Content-Type': 'application/json'})
        with urlopen(request, timeout=10) as response:
            result = json.load(response)
        assert result['action_type'] == action, (number, result)
        if tile:
            assert result['tile_label'] == tile, (number, result)
        if number == 1:
            assert set(result['huanpai_tiles']) == {'Tile(wan,1)', 'Tile(wan,6)', 'Tile(wan,9)'}
            assert result['exchange_kept'] == ['Tile(wan,3)', 'Tile(wan,4)']
        results.append({'row': number, 'response': result})
    ids = {item['response']['decision_id'] for item in results}
    logged = {}
    for filename in Path(TRACE_DIR).glob('*.jsonl'):
        for line in filename.read_text(encoding='utf-8').splitlines():
            record = json.loads(line)
            identifier = record.get('response', {}).get('decision_id')
            if identifier in ids:
                assert record['kind'] == 'diagnostic'
                assert record['revision'] == REVISION
                logged[identifier] = record['response']
    assert len(logged) == len(results)
    assert all(logged[item['response']['decision_id']] == item['response'] for item in results)
    output = {'health': health, 'checks_passed': len(results),
              'response_journal_verified': True, 'results': results}
    (directory / 'live_verification_exchange.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'revision': REVISION, 'checks_passed': len(results),
                      'response_journal_verified': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()

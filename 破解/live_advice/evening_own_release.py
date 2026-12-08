"""Verify an immutable own-turn release before enabling its model."""
import hashlib
import json
from pathlib import Path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def verify_bundle(root, folder, *, staged=False):
    root, folder = Path(root).resolve(), Path(folder).resolve()
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
    if manifest.get('schema') != 'evening-own-turn-release-v1':
        raise ValueError('Unknown own-turn release schema')
    if manifest.get('release_revision') != digest({k: v for k, v in manifest.items()
                                                  if k != 'release_revision'})[:16]:
        raise ValueError('Release manifest identity differs')
    for name, expected in manifest['files'].items():
        path = ((folder / 'launcher.next.py') if staged and name == 'launch_robot.py'
                else (root / name)).resolve()
        if not path.is_relative_to(root) or sha(path) != expected:
            raise ValueError('Frozen release file changed: ' + name)
    evidence = manifest['evidence']
    for field in ('audit', 'result', 'parity', 'selection', 'model'):
        if evidence[field] not in manifest['files']:
            raise ValueError('Unbound own-turn evidence: ' + field)
    load = lambda field: json.loads((root / evidence[field]).read_text(encoding='utf8'))
    audit, result, parity, selection, model = (load(field) for field in
                                             ('audit', 'result', 'parity', 'selection', 'model'))
    selected = selection['selected']
    if (audit.get('valid') is not True or audit.get('complete_games_per_arm') != 128
            or audit.get('trace_and_complete_ledger_replayed') is not True
            or audit.get('selected') != selected or result.get('selected') != selected
            or result.get('valid') is not True or len(result.get('rows', [])) != 128
            or audit.get('result_sha256') != manifest['files'][evidence['result']]
            or audit.get('source_sha256') != result.get('source_sha256')
            or selection.get('source_sha256') != result.get('source_sha256')
            or selection.get('heldout_inspected_for_selection') is not False
            or result.get('summary') != audit.get('summary')):
        raise ValueError('Complete independently bound 128-game evidence required')
    metrics = audit['summary']
    baseline, measured = metrics['baseline'], metrics[selected]
    if (baseline['games'] != 128 or measured['games'] != 128
            or measured['total_net'] <= baseline['total_net']):
        raise ValueError('Incremental release requires measured paired net improvement')
    if (manifest['paired_net_improvement'] != measured['total_net'] - baseline['total_net']
            or manifest['normalized_29_net'] != measured['total_net'] * 29 / 128
            or manifest['absolute_goal_met'] is not (measured['total_net'] * 29 / 128 > 100)):
        raise ValueError('Release headline differs from its measured evidence')
    if (parity.get('valid') is not True
            or parity.get('evaluation_source_sha256') != result['source_sha256']
            or parity.get('bridge_source_sha256') != manifest['files'].get('live_advice/evening_own_actions.py')
            or not any(row.get('model') == selected and row.get('complete_trace_and_ledger_equal') is True
                       and row.get('model_sha256') == manifest['files'][evidence['model']]
                       for row in parity.get('records', []))
            or model.get('training_provenance', {}).get('collector_source_sha256') != manifest['producer_source']):
        raise ValueError('Native integration or model provenance differs')
    return manifest, model

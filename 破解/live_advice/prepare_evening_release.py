"""Capture the explicitly versioned evening service and its runtime sources."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'artifacts/evening-corrections-v1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    if (FOLDER / 'installation-receipt.json').exists():
        raise ValueError('The installed release is frozen')
    FOLDER.mkdir(parents=True, exist_ok=True)
    parent_folder = ROOT / 'artifacts/manual-ron-advice-v2'
    parent = json.loads((parent_folder / 'manifest.json').read_text(encoding='utf8'))
    for name, expected in parent['files'].items():
        if name != 'launch_robot.py' and sha(ROOT / name) != expected:
            raise ValueError('Parent runtime source changed: ' + name)
    model = parent_folder / 'model.json'
    (FOLDER / 'model.json').write_bytes(model.read_bytes())
    names = set(parent['files']) | {
        'live_advice/service_v3.py', 'live_advice/evening_room_scoring.py',
        'artifacts/evening-corrections-v1/model.json',
    }
    files = {name: sha(ROOT / name) for name in sorted(names)}
    proof = {'files': files, 'producer_source': parent['producer_source'],
             'parent_release': parent['release_revision'],
             'scoring_scope': 'complete evening options, observed rooms retained',
             'cash_model_retrained': False, 'manual_hu_confirmation_preserved': True,
             'evening_profit_target_met': False}
    proof['release_revision'] = hashlib.sha256(
        json.dumps(proof, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:16]
    path = FOLDER / 'manifest.json'
    if path.exists():
        previous = json.loads(path.read_text(encoding='utf8'))
        if previous != proof:
            (FOLDER / ('stage-manifest-' + previous['release_revision'] + '.json')).write_text(
                json.dumps(previous, ensure_ascii=False, indent=2), encoding='utf8')
    path.write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({'release_revision': proof['release_revision'], 'files': len(files)}, ensure_ascii=True))
    return proof


if __name__ == '__main__':
    prepare()

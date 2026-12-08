"""Stage the verified positive own-turn increment without activating it."""
import json
from pathlib import Path
from live_advice.evening_own_release import sha, digest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'artifacts/evening-own-turn-v1'
EVALUATION = 'diagnostics/20261118-evening-action-unit/evaluation/'


def prepare():
    if (FOLDER / 'installation-receipt.json').exists():
        raise ValueError('Installed own-turn release is immutable')
    FOLDER.mkdir(parents=True, exist_ok=True)
    load = lambda name: json.loads((ROOT / name).read_text(encoding='utf8'))
    parent = load('artifacts/evening-corrections-v1/manifest.json')
    evaluation = load(EVALUATION + 'source-manifest.json')
    audit = load(EVALUATION + 'heldout-audit.json')
    selected = load(EVALUATION + 'selection.json')['selected']
    source_model = ROOT / 'diagnostics/20261118-evening-action-unit/fit/formal/models' / (selected + '.json')
    (FOLDER / 'model.json').write_bytes(source_model.read_bytes())
    launcher = (ROOT / 'launch_robot.py').read_text(encoding='utf8')
    if '"service_v3.py"' not in launcher:
        raise ValueError('Expected installed launcher entry required')
    (FOLDER / 'launcher.next.py').write_text(launcher.replace('"service_v3.py"', '"service_v4.py"'), encoding='utf8')
    names = set(parent['files']) | set(evaluation['files']) | {
        'live_advice/evening_own_release.py', 'live_advice/evening_own_actions.py',
        'live_advice/service_v4.py', 'live_advice/prepare_own_release.py',
        'live_advice/install_own_release.py',
        EVALUATION + 'source-manifest.json', EVALUATION + 'heldout-audit.json',
        EVALUATION + 'heldout.json', EVALUATION + 'selection.json',
        'diagnostics/20261118-evening-action-unit/native-bridge-parity.json',
        'artifacts/evening-own-turn-v1/model.json', 'artifacts/evening-own-turn-v1/launcher.next.py',
    }
    files = {name: sha(ROOT / name) for name in sorted(names)}
    for source in (parent, evaluation):
        for name, expected in source['files'].items():
            if files[name] != expected:
                raise ValueError('Prerelease source changed: ' + name)
    files['launch_robot.py'] = sha(FOLDER / 'launcher.next.py')
    proof = dict(schema='evening-own-turn-release-v1', files=files,
                 previous_launcher_sha256=sha(ROOT / 'launch_robot.py'),
                 parent_revision=parent['release_revision'],
                 producer_source=load('diagnostics/20261118-evening-action-unit/source-manifest.json')['source_sha256'],
                 paired_net_improvement=audit['paired']['total_delta'],
                 normalized_29_net=audit['summary'][selected]['normalized_29_net'],
                 absolute_goal_met=audit['net_goal_met'], real_room_profit_proven=False,
                 evidence=dict(audit=EVALUATION + 'heldout-audit.json', result=EVALUATION + 'heldout.json',
                               selection=EVALUATION + 'selection.json',
                               parity='diagnostics/20261118-evening-action-unit/native-bridge-parity.json',
                               model='artifacts/evening-own-turn-v1/model.json'))
    proof['release_revision'] = digest(proof)[:16]
    (FOLDER / 'manifest.json').write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(dict(revision=proof['release_revision'], files=len(files),
                          paired_net_improvement=proof['paired_net_improvement'], production_enabled=False)))
    return proof


if __name__ == '__main__':
    prepare()

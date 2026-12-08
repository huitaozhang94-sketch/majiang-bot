import json
from pathlib import Path

import pytest

from live_advice.evening_own_release import digest, sha, verify_bundle


def bundle(tmp_path, *, net=181, baseline=154):
    folder = tmp_path / 'release'
    folder.mkdir()
    files = {}

    def write(name, value):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding='utf8')
        files[name] = sha(path)
        return name

    write('live_advice/evening_own_actions.py', 'native bridge')
    model = write('release/model.json', dict(training_provenance=dict(collector_source_sha256='producer')))
    summary = {name: dict(games=128, total_net=value, normalized_29_net=value * 29 / 128)
               for name, value in [('baseline', baseline), ('l2-300', net)]}
    result = write('result.json', dict(selected='l2-300', source_sha256='source', valid=True,
                                     rows=[{}] * 128, summary=summary))
    audit = write('audit.json', dict(valid=True, complete_games_per_arm=128,
                                    trace_and_complete_ledger_replayed=True, selected='l2-300',
                                    result_sha256=files[result], source_sha256='source', summary=summary))
    selection = write('selection.json', dict(selected='l2-300', source_sha256='source',
                                             heldout_inspected_for_selection=False))
    parity = write('parity.json', dict(valid=True, evaluation_source_sha256='source',
                                      bridge_source_sha256=files['live_advice/evening_own_actions.py'],
                                      records=[dict(model='l2-300', complete_trace_and_ledger_equal=True,
                                                    model_sha256=files[model])]))
    manifest = dict(schema='evening-own-turn-release-v1', files=files, producer_source='producer',
                    evidence=dict(audit=audit, result=result, selection=selection, parity=parity, model=model),
                    paired_net_improvement=net - baseline, normalized_29_net=net * 29 / 128,
                    absolute_goal_met=net * 29 / 128 > 100)
    save_manifest(folder, manifest)
    return folder, manifest


def save_manifest(folder, manifest):
    manifest.pop('release_revision', None)
    manifest['release_revision'] = digest(manifest)[:16]
    (folder / 'manifest.json').write_text(json.dumps(manifest), encoding='utf8')


def test_positive_increment_allowed_without_claiming_absolute_goal(tmp_path):
    folder, _ = bundle(tmp_path)
    manifest, model = verify_bundle(tmp_path, folder)
    assert manifest['paired_net_improvement'] == 27
    assert manifest['absolute_goal_met'] is False
    assert model['training_provenance']['collector_source_sha256'] == 'producer'


def test_reject_changed_model_and_changed_validation_result(tmp_path):
    folder, _ = bundle(tmp_path)
    (folder / 'model.json').write_text('{}')
    with pytest.raises(ValueError, match='Frozen release file changed'):
        verify_bundle(tmp_path, folder)


@pytest.mark.parametrize('net', [154, 153])
def test_no_gain_is_not_published_as_an_increment(tmp_path, net):
    folder, _ = bundle(tmp_path, net=net)
    with pytest.raises(ValueError, match='paired net improvement'):
        verify_bundle(tmp_path, folder)


def test_unbound_evidence_and_invented_goal_claim_are_rejected(tmp_path):
    folder, manifest = bundle(tmp_path)
    manifest['absolute_goal_met'] = True
    save_manifest(folder, manifest)
    with pytest.raises(ValueError, match='headline'):
        verify_bundle(tmp_path, folder)
    manifest['absolute_goal_met'] = False
    manifest['evidence']['audit'] = 'unfrozen.json'
    save_manifest(folder, manifest)
    with pytest.raises(ValueError, match='Unbound'):
        verify_bundle(tmp_path, folder)

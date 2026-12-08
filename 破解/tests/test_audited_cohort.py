"""An unchanged source label cannot excuse mutated audited cash targets."""
import hashlib
import json
import pytest


def fixture(tmp_path):
    data=tmp_path/'games';data.mkdir();raw=data/'1.json'
    raw.write_text(json.dumps({'source':'same-source','future_net':4}),encoding='utf8')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    audit=tmp_path/'audit.json';audit.write_text(json.dumps({'source':'same-source',
        'all_baseline_continuations_reproduced':True,'all_future_cash_ledgers_reconcile':True,
        'data_file_sha256':{'1.json':sha(raw)}}),encoding='utf8')
    return data,raw,audit,sha(audit)


def test_audited_hashes_reject_cash_mutation_even_with_same_source_field(tmp_path):
    from training.audited_cohort import verify_audited_files
    data,raw,audit,digest=fixture(tmp_path)
    assert verify_audited_files(data,audit,[1],source='same-source',audit_sha256=digest)
    raw.write_text(json.dumps({'source':'same-source','future_net':99}),encoding='utf8')
    with pytest.raises(ValueError,match='audited'):verify_audited_files(data,audit,[1],source='same-source',audit_sha256=digest)


def test_changed_audit_is_not_silently_accepted(tmp_path):
    from training.audited_cohort import verify_audited_files
    data,raw,audit,digest=fixture(tmp_path);audit.write_text('{}',encoding='utf8')
    with pytest.raises(ValueError,match='audit'):verify_audited_files(data,audit,[1],source='same-source',audit_sha256=digest)

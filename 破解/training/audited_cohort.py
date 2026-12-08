"""Bind model/collector inputs to an existing complete-label integrity audit."""
import hashlib
import json
from pathlib import Path


def verify_audited_files(data_dir,audit_path,seeds,*,source,audit_sha256):
    data_dir=Path(data_dir);audit_path=Path(audit_path)
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if sha(audit_path)!=audit_sha256:raise ValueError('registered audit file changed')
    audit=json.loads(audit_path.read_text(encoding='utf8'))
    if (audit.get('source')!=source or audit.get('all_baseline_continuations_reproduced') is not True
        or audit.get('all_future_cash_ledgers_reconcile') is not True or not isinstance(audit.get('data_file_sha256'),dict)):
        raise ValueError('complete matching audit required')
    if not isinstance(seeds,list) or len(set(seeds))!=len(seeds) or any(type(s) is not int for s in seeds):
        raise ValueError('explicit unique integer cohort required')
    checked={}
    for seed in seeds:
        name=f'{seed}.json';expected=audit['data_file_sha256'].get(name)
        if not isinstance(expected,str) or sha(data_dir/name)!=expected:raise ValueError('audited raw target file changed: '+name)
        checked[name]=expected
    return checked

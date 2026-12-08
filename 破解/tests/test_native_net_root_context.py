"""Regression for actual native replacement draws omitted from root context."""
import importlib.util
import json
from pathlib import Path


def test_known_kong_replacement_roots_are_refused_until_context_is_bound(tmp_path):
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261116-unified-net-value/extract_net_roots.py'
    spec=importlib.util.spec_from_file_location('net_root_extractor_regression',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.run(output_dir=tmp_path)
    rows=[json.loads(s) for s in (tmp_path/'net-public-roots.jsonl').read_text(encoding='utf8').splitlines()]
    ids={r['case']['case_id'] for r in rows}
    assert 'net-hand_20261116_205959-63663' not in ids
    assert 'net-hand_20261116_205959-64530' not in ids
    audit=json.loads((tmp_path/'net-public-roots.audit.json').read_text(encoding='utf8'))
    assert audit['rejected_counts']['unbound_prior_kong_context']>=2

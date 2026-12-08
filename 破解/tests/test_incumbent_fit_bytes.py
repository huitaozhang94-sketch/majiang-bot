import hashlib
import importlib.util
from pathlib import Path

from test_incumbent_cash_improvement import fixture


def test_incumbent_binding_preserves_windows_crlf_bytes(tmp_path):
    p=Path(__file__).parents[1]/'diagnostics/20261118-incumbent-iteration/fit_pipeline_v2.py'
    spec=importlib.util.spec_from_file_location('incumbent_fit_raw_bytes_test',p)
    F=importlib.util.module_from_spec(spec);spec.loader.exec_module(F)
    I,_,text,_,_,_=fixture()
    import json
    pretty=json.dumps(json.loads(text),indent=2,ensure_ascii=False).replace('\n','\r\n')
    path=tmp_path/'incumbent.json';path.write_bytes(pretty.encode('utf8'))
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    loaded=F.read_reference(path,digest)
    assert loaded.encode('utf8')==path.read_bytes()
    assert I.reference(loaded,digest)==json.loads(text)

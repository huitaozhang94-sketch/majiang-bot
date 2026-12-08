"""Staged packaging must retain the current application's existing features."""
import importlib
import importlib.util
import json
import marshal
from pathlib import Path
import struct
import sys
from types import CodeType, ModuleType
from unittest.mock import patch
import zlib

import pytest
from PyInstaller.archive.readers import CArchiveReader
from PyInstaller.archive.writers import CArchiveWriter


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "native_ui"))


def builder():
    assert importlib.util.find_spec("build_wechat4_adapter") is not None, "WeChat 4 staging builder is missing"
    return importlib.import_module("build_wechat4_adapter")


def make_source(tmp_path, extra_module=None):
    """A real readable CArchive with old extensions, duplicate options and overlay."""
    codes = {
        "vision.decoder_bridge": compile("events.append('original-decoder')\nvalue = 41", "vision/decoder_bridge.py", "exec"),
        "native_advice_extension": compile("prior_feature = True", "native_advice_extension.py", "exec"),
        "native_manual_control": compile("manual_gate = True", "native_manual_control.py", "exec"),
        "license.auth": compile("unchanged_license = True", "license/auth.py", "exec"),
    }
    if extra_module:
        codes[extra_module] = compile("already_present = True", extra_module + ".py", "exec")
    pyz = bytearray(b"PYZ\0" + importlib.util.MAGIC_NUMBER + b"\0" * 4)
    toc = []
    for name, code in codes.items():
        blob = zlib.compress(marshal.dumps(code), 3)
        toc.append((name, (0, len(pyz), len(blob))))
        pyz.extend(blob)
    toc_offset = len(pyz)
    pyz.extend(marshal.dumps(toc))
    pyz[8:12] = struct.pack("!i", toc_offset)
    (tmp_path / "PYZ.pyz").write_bytes(pyz)
    (tmp_path / "main.py").write_text("original_main = 'keep exact compressed bytes'", encoding="utf8")
    (tmp_path / "asset.dat").write_bytes(b"existing-assets\x00\xff" * 30)
    package = tmp_path / "fixture.pkg"
    CArchiveWriter(str(package), [
        ("pyi-option", "", False, "o"),
        ("main", str(tmp_path / "main.py"), True, "s"),
        ("PYZ.pyz", str(tmp_path / "PYZ.pyz"), False, "z"),
        ("asset.dat", str(tmp_path / "asset.dat"), True, "x"),
        ("pyi-option", "", False, "o"),
    ], "python312.dll")
    source = tmp_path / "installed.exe"
    source.write_bytes(b"MZ-preserved-bootloader\0" + package.read_bytes() + b"unchanged-overlay")
    extensions = {}
    for name, text in {
        "ssl_capture": "CAPTURE_PROTOCOL = 4\n",
        "wechat4_native_adapter": "def install(namespace):\n    namespace['adapter_installed'] = True\n",
    }.items():
        path = tmp_path / (name + ".py")
        path.write_text(text, encoding="utf8")
        extensions[name] = path
    return source, extensions


def test_wrapper_executes_original_once_then_registers_adapter():
    B = builder()
    original = compile("events.append('original')\nvalue = 41", "decoder.py", "exec")
    wrapped = B.wrap_decoder(original)
    embedded = [value for value in wrapped.co_consts if isinstance(value, CodeType)]
    assert len(embedded) == 1
    assert B.canonical(embedded[0]) == B.canonical(original)
    events = []
    adapter = ModuleType("wechat4_native_adapter")
    def install(namespace):
        events.append(("install", namespace["value"]))
        namespace["value"] += 1
    adapter.install = install
    namespace = {"events": events}
    with patch.dict(sys.modules, wechat4_native_adapter=adapter):
        exec(wrapped, namespace)
    assert events == ["original", ("install", 41)]
    assert namespace["value"] == 42


def test_wrapper_does_not_run_install_if_original_import_fails():
    B = builder()
    original = compile("raise RuntimeError('original import failure')", "decoder.py", "exec")
    namespace = {}
    adapter = ModuleType("wechat4_native_adapter")
    adapter.install = lambda scope: scope.update(installed=True)
    with patch.dict(sys.modules, wechat4_native_adapter=adapter), pytest.raises(RuntimeError, match="original import failure"):
        exec(B.wrap_decoder(original), namespace)
    assert "installed" not in namespace


def test_build_preserves_real_archive_main_extensions_options_and_source(tmp_path):
    B = builder()
    source, extensions = make_source(tmp_path)
    raw = source.read_bytes()
    old = CArchiveReader(str(source))
    manifest = B.build(source, tmp_path / "staging", extension_paths=extensions)
    destination = Path(manifest["staged"])
    new = CArchiveReader(str(destination))
    final = destination.read_bytes()
    assert source.read_bytes() == raw
    assert Path(manifest["backup"]).read_bytes() == raw
    assert final != raw
    assert old.options == new.options == ["pyi-option", "pyi-option"]
    assert final[:new._start_offset] == b"MZ-preserved-bootloader\0"
    assert final[new._end_offset:] == b"unchanged-overlay"
    for name in ("main", "asset.dat"):
        assert B.archive_blob(raw, old, old.toc[name]) == B.archive_blob(final, new, new.toc[name])
    before_pyz = old.open_embedded_archive("PYZ.pyz")
    after_pyz = new.open_embedded_archive("PYZ.pyz")
    for name in ("native_advice_extension", "native_manual_control", "license.auth"):
        assert B.pyz_blob(old.extract("PYZ.pyz"), before_pyz.toc[name]) == B.pyz_blob(new.extract("PYZ.pyz"), after_pyz.toc[name])
    assert set(after_pyz.toc) == set(before_pyz.toc) | {"ssl_capture", "wechat4_native_adapter"}
    assert manifest["changed_pyz_members"] == ["vision.decoder_bridge"]
    assert manifest["changed_carchive_members"] == ["PYZ.pyz"]
    assert manifest["unchanged_pyz_members"] == 3
    assert manifest["unchanged_carchive_members"] == 4
    assert manifest["source_sha256"] != manifest["staged_sha256"]
    assert json.loads((destination.parent / "manifest.json").read_text(encoding="utf8")) == manifest


@pytest.mark.parametrize("duplicate", ["ssl_capture", "wechat4_native_adapter"])
def test_build_rejects_duplicate_new_modules_without_touching_source(tmp_path, duplicate):
    B = builder()
    source, extensions = make_source(tmp_path, extra_module=duplicate)
    original = source.read_bytes()
    with pytest.raises(ValueError, match="already present"):
        B.build(source, tmp_path / "staging", extension_paths=extensions)
    assert source.read_bytes() == original


def test_build_rejects_replacing_source(tmp_path):
    B = builder()
    source, extensions = make_source(tmp_path)
    target = tmp_path / "staging" / "WeileMahjongBot.wechat4.exe"
    target.parent.mkdir()
    target.write_bytes(source.read_bytes())
    original = target.read_bytes()
    with pytest.raises(ValueError, match="source"):
        B.build(target, target.parent, extension_paths=extensions)
    assert target.read_bytes() == original

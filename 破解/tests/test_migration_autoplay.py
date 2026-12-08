"""Migration regressions at process, script and executable launch boundaries."""
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
import launch_robot_v2 as launcher
import ssl_capture as capture


def test_network_selection_excludes_wxwork_and_unloaded_flue(monkeypatch):
    device = SimpleNamespace(enumerate_processes=lambda: [
        SimpleNamespace(pid=pid, name='WeChatAppEx.exe') for pid in (1, 2, 3, 4)])
    rows = [
        dict(pid=1, kind='wmpf', sub='network.mojom.NetworkService', flue=True),
        dict(pid=2, kind='xwechat', sub='network.mojom.NetworkService', flue=False),
        dict(pid=3, kind='xwechat', sub='flue.mojom.ILinkServiceHost', flue=True),
        dict(pid=4, kind='xwechat', sub='network.mojom.NetworkService', flue=True),
    ]
    monkeypatch.setattr(subprocess, 'run', lambda *a, **kw: SimpleNamespace(
        returncode=0, stdout=json.dumps(rows)))
    assert capture.pick_pid(SimpleNamespace(get_local_device=lambda: device), network_only=True) == 4


def test_launcher_passes_verified_network_pid(monkeypatch):
    monkeypatch.setattr(launcher.Path, 'is_file', lambda path: True)
    monkeypatch.setattr(launcher, 'ensure_device_token', lambda *a: None)
    monkeypatch.setattr(capture, 'list_containers', lambda: [
        dict(pid=56800, kind='xwechat', sub='network.mojom.NetworkService', flue=True)], raising=False)
    started = []
    monkeypatch.setattr(launcher.subprocess, 'Popen', lambda args, **kw: started.append(args))
    launcher.WindowsDesktop.start_bot(None)
    assert '--decoder-pid' in started[0]
    assert started[0][started[0].index('--decoder-pid') + 1] == '56800'


def test_rotated_network_pid_is_rediscovered_and_ilink_does_not_win(monkeypatch):
    rows = [dict(pid=1, kind='xwechat', sub='flue.mojom.ILinkServiceHost', flue=True),
            dict(pid=42, kind='xwechat', sub='network.mojom.NetworkService', flue=True)]
    monkeypatch.setattr(capture, 'list_containers', lambda: rows)
    assert capture.pick_pid(None, wanted=10, network_only=True) == 42
    rows.pop()
    assert capture.pick_pid(None, wanted=10, network_only=True) is None


def test_python_without_numpy_is_skipped(monkeypatch, tmp_path):
    missing = tmp_path / 'python.exe'
    available = tmp_path / 'with-numpy/python.exe'
    missing.touch()
    available.parent.mkdir()
    available.touch()
    monkeypatch.setattr(launcher.sys, 'executable', str(missing))
    monkeypatch.setattr(launcher.shutil, 'which', lambda name: str(available))
    monkeypatch.setattr(launcher.Path, 'glob', lambda *a: [])
    # A bare version check succeeds for both interpreters; only a numpy import
    # detects the missing runtime dependency.
    def run(args, **kwargs):
        return SimpleNamespace(returncode=1 if args[0] != str(available) and 'import numpy' in args[-1] else 0)
    monkeypatch.setattr(launcher.subprocess, 'run', run)
    assert launcher.find_python() == available


@pytest.mark.parametrize('size,want', [(0xE7DD000, [0x598270, 0x4FB4280]),
                                      (0xE708000, [0x595170, 0x4EFB3F0]),
                                      (1234, [])])
def test_capture_script_selects_matching_image_before_attaching(tmp_path, size, want):
    node = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
    if not node.is_file():
        pytest.skip('Node is unavailable for the JS boundary test')
    harness = r'''
const vm = require('vm');
const fs = require('fs');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const attached = [], messages = [];
const signatures = new Map(input.want.map((address, i) => [address,
  i === 0 ? '415741564154565755534883ec504489' : '4157415641554154565755534881ec38']));
function pointer(address) {
  return {address, add: n => pointer(address+n), toString: () => String(address),
    readByteArray: n => Buffer.from(signatures.get(address) || '00'.repeat(n), 'hex')};
}
vm.runInNewContext(input.source, {
  Process: {findModuleByName: () => ({base: pointer(0), size: input.size})},
  Interceptor: {attach: address => attached.push(address.address)},
  send: value => messages.push(value), Uint8Array
});
process.stdout.write(JSON.stringify({attached,messages}));
'''
    script = tmp_path / 'harness.js'
    script.write_text(harness, encoding='utf8')
    result = subprocess.run([str(node), str(script)], input=json.dumps(
        dict(source=capture.make_capture_js(), size=size, want=want)),
        capture_output=True, text=True, check=True)
    outcome = json.loads(result.stdout)
    assert outcome['attached'] == want
    if want:
        assert any(row.get('t') == 'ready' and row.get('hooked') == 2 for row in outcome['messages'])
    else:
        assert any(row.get('t') == 'fatal' for row in outcome['messages'])

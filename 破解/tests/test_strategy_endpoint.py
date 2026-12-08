import json
from pathlib import Path
from unittest.mock import patch

import pytest

import launch_robot_v2 as launcher


def test_client_uses_distribution_login_without_gameplay_url_override(monkeypatch):
    monkeypatch.setenv("LICENSE_SERVER", "http://127.0.0.1:8102")
    with patch.object(launcher.subprocess, "Popen") as popen, patch.object(Path, "is_file", return_value=True):
        launcher.WindowsDesktop.start_bot(None)
    args = popen.call_args.args[0]
    assert args[0] == str(launcher.BOT_EXE)
    assert "--remote-decide-url" not in args
    assert "--hook-offset-server" not in args
    assert args[args.index("--license-server") + 1] == (
        "https://license.3xyou.club/distribution/mahjong/verifyDevice")
    assert args[args.index("--apply-license-url") + 1] == (
        "https://license.3xyou.club/distribution/mahjong/applyLicense")
    assert popen.call_args.kwargs["env"]["LICENSE_SERVER"] == (
        "https://license.3xyou.club/distribution/mahjong/verifyDevice")


def test_launcher_requires_named_strategy_service():
    with patch.object(launcher, "urlopen_local") as opener:
        response = opener.return_value.__enter__.return_value
        response.status = 200
        for name, expected in (("", False), ("mahjong-strategy", True)):
            response.read.return_value = json.dumps(dict(ok=1, service=name, status="healthy")).encode()
            assert launcher.strategy_healthy() is expected
        assert opener.call_args.args == ("http://127.0.0.1:8102/health",)


def test_strategy_endpoint_only_delegates_gameplay_routes():
    from http.server import BaseHTTPRequestHandler
    from types import SimpleNamespace
    from live_advice.strategy_endpoint import strategy_handler

    calls = []
    class Gameplay:
        def _body(self):
            return {"test": 1}

        def _send(self, data, code=200):
            calls.append((self.path, data, code))

        def do_GET(self):
            self._send({"ok": 1, "status": "healthy", "revision": "tested"})

        def handle_decide_state(self, body):
            self._send(dict(action_type="discard", received=body))

        def handle_decide(self, body):
            self._send(dict(action_type="wait"))

    handler = strategy_handler(SimpleNamespace(Handler=Gameplay))
    assert handler.__bases__ == (BaseHTTPRequestHandler,)
    instance = object.__new__(handler)
    for method, path in (("GET", "/health"), ("POST", "/decide_state"), ("POST", "/decide"),
                         ("POST", "/report_state"), ("POST", "/other"), ("GET", "/"), ("POST", "/health")):
        instance.path = path
        getattr(instance, "do_" + method)()
    assert [r[2] for r in calls] == [200, 200, 200, 200, 404, 404, 404]
    assert calls[0][1] == dict(service="mahjong-strategy", status="healthy", ok=1, revision="tested")
    assert calls[1][1]["received"] == {"test": 1}
    assert calls[2][1]["action_type"] == "wait"


def test_strategy_start_failure_blocks_new_panel():
    from types import SimpleNamespace
    desktop = SimpleNamespace(strategy_healthy=lambda: False,
                              start_strategy=lambda: SimpleNamespace(poll=lambda: 1),
                              monotonic=lambda: 0)
    with pytest.raises(launcher.LauncherError, match="8102"):
        launcher.launch(desktop)


def test_cold_and_existing_panel_only_need_strategy_and_window_services():
    from types import SimpleNamespace
    events = []
    processes = []
    def start_bot():
        events.append('start_bot')
        processes.append(launcher.Process(77, str(launcher.BOT_EXE)))
    desktop = SimpleNamespace(strategy_healthy=lambda: True, monotonic=lambda: 0,
                              processes=lambda: processes, find_panel=lambda pids: 42 if 77 in pids else None,
                              restore_panel=lambda hwnd: events.append(hwnd), start_bot=start_bot)
    for _ in range(2):
        assert launcher.launch(desktop) == 42
    assert events == ['start_bot', 42, 42]


def test_old_helper_invocation_does_not_open_the_panel(monkeypatch):
    monkeypatch.setattr(launcher.sys, 'argv', ['launch_robot_v2.py', '--guard'])
    with patch.object(launcher, 'launch') as launch:
        assert launcher.main() == 2
    launch.assert_not_called()

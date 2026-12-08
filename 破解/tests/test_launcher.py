"""Launcher regressions; all process and GUI side effects stay in doubles."""
from contextlib import nullcontext
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    import launch_robot as launcher
except ModuleNotFoundError:
    launcher = None

TARGET = r"D:\EDY_桌面\MAJIANG\解包\WeileMahjongBot\WeileMahjongBot.exe"
OTHER = r"C:\Unrelated\WeileMahjongBot.exe"


class FakeDesktop:
    def __init__(self, processes=(), panel_at=None, health_at=0):
        self.now = 0
        self.entries = list(processes)
        self.panel_at = panel_at
        self.health_at = health_at
        self.events = []
        self.created_at = None

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def healthy(self):
        return self.health_at is not None and self.now >= self.health_at

    def start_service(self):
        self.events.append(("service", self.now))
        return SimpleNamespace(poll=lambda: None)

    def processes(self):
        return list(self.entries)

    def find_panel(self, pids):
        if self.panel_at is not None and self.now >= self.panel_at and 22 in pids:
            return 222
        if self.created_at is not None and self.now >= self.created_at + 1 and 99 in pids:
            return 999
        return None

    def restore_panel(self, hwnd):
        self.events.append(("restore", hwnd, self.now))

    def terminate_bot(self, pid):
        self.events.append(("terminate", pid, self.now))
        self.entries = [item for item in self.entries if item.pid != pid]

    def ensure_token_guard(self):
        self.events.append(("guard", self.now))

    def start_bot(self):
        self.events.append(("start", self.now))
        self.created_at = self.now
        self.entries.append(SimpleNamespace(pid=99, path=TARGET))


class LauncherPolicyTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(launcher, "The unified launcher is not implemented")

    def run_launch(self, desktop, **kwargs):
        return launcher.launch(desktop, existing_wait=3, startup_wait=4,
                               service_wait=2, **kwargs)

    def test_hidden_or_minimized_existing_panel_is_restored_without_restart(self):
        desktop = FakeDesktop([SimpleNamespace(pid=22, path=TARGET)], panel_at=0)
        self.assertEqual(self.run_launch(desktop), 222)
        self.assertEqual(desktop.events, [("restore", 222, 0)])

    def test_slow_existing_panel_gets_time_to_appear(self):
        desktop = FakeDesktop([SimpleNamespace(pid=22, path=TARGET)], panel_at=2)
        self.assertEqual(self.run_launch(desktop), 222)
        self.assertEqual(desktop.events, [("restore", 222, 2)])

    def test_windowless_process_restart_never_kills_same_name_elsewhere(self):
        desktop = FakeDesktop([SimpleNamespace(pid=22, path=TARGET.upper()),
                               SimpleNamespace(pid=55, path=OTHER)])
        self.assertEqual(self.run_launch(desktop), 999)
        killed = [event for event in desktop.events if event[0] == "terminate"]
        self.assertEqual(killed, [("terminate", 22, 3)])
        self.assertTrue(any(item.pid == 55 for item in desktop.entries))

    def test_panel_appearing_at_wait_boundary_is_not_killed(self):
        desktop = FakeDesktop([SimpleNamespace(pid=22, path=TARGET)], panel_at=3)
        self.assertEqual(self.run_launch(desktop), 222)
        self.assertFalse(any(event[0] == "terminate" for event in desktop.events))

    def test_unhealthy_service_prevents_bot_restart(self):
        desktop = FakeDesktop([SimpleNamespace(pid=22, path=TARGET)], health_at=None)
        with self.assertRaisesRegex(launcher.LauncherError, "8100"):
            self.run_launch(desktop)
        self.assertEqual(desktop.events, [("service", 0)])

    def test_service_becomes_healthy_before_new_bot_launch(self):
        desktop = FakeDesktop(health_at=1)
        self.assertEqual(self.run_launch(desktop), 999)
        self.assertEqual(desktop.events[:3], [("service", 0), ("guard", 1), ("start", 1)])

    def test_missing_window_after_new_launch_is_an_error(self):
        desktop = FakeDesktop()
        desktop.find_panel = lambda pids: None
        with self.assertRaisesRegex(launcher.LauncherError, "控制面板"):
            self.run_launch(desktop)
        self.assertEqual(len([e for e in desktop.events if e[0] == "start"]), 1)

    def test_service_early_exit_does_not_wait_full_timeout(self):
        desktop = FakeDesktop(health_at=None)
        desktop.start_service = lambda: SimpleNamespace(poll=lambda: 1)
        with self.assertRaisesRegex(launcher.LauncherError, "srv_out.txt"):
            self.run_launch(desktop)
        self.assertLess(desktop.now, 2)


class LauncherBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(launcher, "The unified launcher is not implemented")

    def test_http_200_with_wrong_json_is_not_considered_healthy(self):
        for payload in (b"<html>Other service</html>", b'{"ok":0}', b'[]'):
            response = SimpleNamespace(status=200, read=lambda n: payload)
            with patch.object(launcher, "urlopen_local") as opener:
                opener.return_value.__enter__.return_value = response
                self.assertFalse(launcher.service_healthy())
        response = SimpleNamespace(status=200, read=lambda n: b'{"ok":1,"status":"healthy"}')
        with patch.object(launcher, "urlopen_local") as opener:
            opener.return_value.__enter__.return_value = response
            self.assertTrue(launcher.service_healthy())

    def test_native_launch_uses_gui_mode_and_local_endpoints_without_console(self):
        desktop = launcher.WindowsDesktop()
        with patch.object(launcher.subprocess, "Popen") as popen:
            desktop.start_bot()
        args, options = popen.call_args
        command = args[0]
        self.assertEqual(command[0], TARGET)
        self.assertEqual(command[command.index("--mode") + 1], "window")
        self.assertEqual(command[command.index("--ai-mode") + 1], "solo")
        self.assertEqual(command[command.index("--remote-decide-url") + 1], "http://127.0.0.1:8100")
        self.assertEqual(command[command.index("--hook-offset-server") + 1], "http://127.0.0.1:8100/hook-offsets")
        self.assertIn("--no-session-grab", command)
        self.assertIn("--no-collect-mismatch", command)
        self.assertEqual(options["creationflags"] & 0x08000000, 0x08000000)

    def test_service_spawn_uses_verified_advice_entry_and_no_console(self):
        desktop = launcher.WindowsDesktop()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(launcher, "SRV_LOG", Path(directory) / "srv_out.txt"), \
                 patch.object(launcher, "find_python", return_value=Path(r"C:\Python\python.exe")), \
                 patch.object(launcher.subprocess, "Popen") as popen:
                desktop.start_service()
        args, options = popen.call_args
        self.assertTrue(args[0][2].endswith(os.path.join("live_advice", "service_v4.py")))
        self.assertTrue(launcher.SRV.is_file())
        self.assertEqual(options["creationflags"] & 0x08000000, 0x08000000)

    def test_only_real_title_owned_by_target_process_is_reused_even_when_hidden(self):
        desktop = launcher.WindowsDesktop()
        windows = {
            111: (55, "麻将AI控制面板"),
            222: (22, "TkTopLevel"),
            333: (22, "麻将AI控制面板"),
        }
        def enumerate_windows(callback, extra):
            for hwnd in windows:
                callback(hwnd, extra)
            return True
        def owner(hwnd, pid):
            pid._obj.value = windows[hwnd][0]
            return 1
        def title(hwnd, buffer, size):
            buffer.value = windows[hwnd][1]
            return len(buffer.value)
        desktop.user = SimpleNamespace(
            EnumWindows=enumerate_windows,
            GetWindowThreadProcessId=owner,
            GetWindowTextLengthW=lambda hwnd: len(windows[hwnd][1]),
            GetWindowTextW=title,
            IsWindowVisible=lambda hwnd: False,
        )
        self.assertEqual(desktop.find_panel({22}), 333)

    def test_pid_reuse_cannot_terminate_an_unrelated_executable(self):
        desktop = launcher.WindowsDesktop()
        closed = []
        terminated = []
        desktop.kernel = SimpleNamespace(
            OpenProcess=lambda *args: 123,
            CloseHandle=lambda handle: closed.append(handle),
            TerminateProcess=lambda *args: terminated.append(args),
        )
        with patch.object(desktop, "_process_path", return_value=OTHER):
            with self.assertRaisesRegex(launcher.LauncherError, "路径"):
                desktop.terminate_bot(22)
        self.assertEqual(terminated, [])
        self.assertEqual(closed, [123])

    @unittest.skipUnless(os.name == "nt", "Windows named mutex")
    def test_concurrent_launcher_waits_for_lock_and_released_lock_can_be_reused(self):
        import threading
        name = "Local\\MahjongLauncher-test-" + str(os.getpid())
        results = []
        def contender():
            try:
                with launcher.InstanceLock(name, timeout_ms=0):
                    results.append("acquired")
            except launcher.LauncherError:
                results.append("busy")
        with launcher.InstanceLock(name, timeout_ms=0):
            thread = threading.Thread(target=contender)
            thread.start()
            thread.join(2)
        self.assertEqual(results, ["busy"])
        with launcher.InstanceLock(name, timeout_ms=0):
            pass


class LegacyPanelTests(unittest.TestCase):
    def test_service_path_points_to_existing_script(self):
        import panel
        self.assertTrue(Path(panel.SRV).is_file(), panel.SRV)

    def test_start_button_dispatches_unified_launcher_without_console(self):
        import panel
        events = []
        subject = SimpleNamespace(status=SimpleNamespace(config=lambda **kwargs: events.append(kwargs)))
        with patch.object(panel.subprocess, "Popen") as popen, \
             patch.object(panel, "proc_pids", return_value=[22]):
            panel.Panel.start_bot(subject)
        self.assertIsNotNone(popen.call_args, "The launcher must also restore an existing bot")
        args, options = popen.call_args
        self.assertEqual(Path(args[0][1]).name, "launch_robot.py")
        self.assertEqual(options["creationflags"] & 0x08000000, 0x08000000)

    def test_stop_button_only_stops_the_configured_bot_path(self):
        import panel
        killed = []
        desktop = SimpleNamespace(
            processes=lambda: [SimpleNamespace(pid=22, path=TARGET), SimpleNamespace(pid=55, path=OTHER)],
            terminate_bot=lambda pid: killed.append(pid),
        )
        subject = SimpleNamespace(_srv_proc=None, status=SimpleNamespace(config=lambda **kw: None))
        with patch.object(launcher, "WindowsDesktop", return_value=desktop), \
             patch.object(launcher, "InstanceLock", return_value=nullcontext()):
            panel.Panel.stop_all(subject)
        self.assertEqual(killed, [22])


if __name__ == "__main__":
    unittest.main()

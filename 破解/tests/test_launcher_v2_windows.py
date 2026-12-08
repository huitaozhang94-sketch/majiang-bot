from types import SimpleNamespace
from pathlib import Path

import pytest

import launch_robot_v2 as launcher


def desktop_with(windows):
    """Enumerate fake top-level windows through the real launch/selection path."""
    desktop = object.__new__(launcher.WindowsDesktop)
    desktop.enum_callback_type = lambda callback: callback

    def enum_windows(callback, extra):
        for hwnd in windows:
            callback(hwnd, extra)
        return True

    def owner(hwnd, output):
        output._obj.value = windows[hwnd].pid
        return 1

    def copy_text(buffer, value):
        buffer.value = value
        return len(value)

    desktop.user = SimpleNamespace(
        EnumWindows=enum_windows,
        GetWindowThreadProcessId=owner,
        GetWindowTextW=lambda hwnd, out, size: copy_text(out, windows[hwnd].title),
        GetWindowTextLengthW=lambda hwnd: len(windows[hwnd].title),
        GetClassNameW=lambda hwnd, out, size: copy_text(out, windows[hwnd].cls),
        IsWindowVisible=lambda hwnd: windows[hwnd].visible,
        IsWindowEnabled=lambda hwnd: windows[hwnd].enabled,
    )
    return desktop


def window(pid, title, visible=True, enabled=True, cls="TkTopLevel"):
    return SimpleNamespace(pid=pid, title=title, visible=visible, enabled=enabled, cls=cls)


@pytest.mark.parametrize("login", [window(22, "设备登录"), window(22, "", cls="#32770")])
def test_second_shortcut_reuses_visible_prompt_without_restarting(login):
    windows = {1: window(23, launcher.PANEL_TITLE), 2: window(22, "Tk", visible=False)}
    desktop = desktop_with(windows)
    events = []
    entries = []
    desktop.strategy_healthy = lambda: True
    desktop.monotonic = lambda: 0
    desktop.processes = lambda: entries
    desktop.restore_panel = lambda hwnd: events.append(("restore", hwnd))
    desktop.terminate_bot = lambda pid: pytest.fail("visible client must be preserved")

    def start():
        events.append(("start", 22))
        entries.extend([launcher.Process(22, str(launcher.BOT_EXE)),
                        launcher.Process(23, r"C:\Other\WeileMahjongBot.exe")])
        windows[3] = login

    desktop.start_bot = start
    for _ in range(2):
        assert launcher.launch(desktop, existing_wait=0, startup_wait=0) == 3
    assert events == [("start", 22), ("restore", 3), ("restore", 3)]


def test_interactive_main_panel_wins_then_visible_prompt_then_hidden_panel():
    windows = {1: window(22, "客户端登录"), 2: window(22, launcher.PANEL_TITLE)}
    desktop = desktop_with(windows)
    assert desktop.find_panel({22}) == 2
    windows[2].enabled = False
    assert desktop.find_panel({22}) == 1
    windows[2].visible = False
    windows[2].enabled = True
    assert desktop.find_panel({22}) == 1
    windows[1].visible = False
    assert desktop.find_panel({22}) == 2


def test_hidden_helpers_and_visible_foreign_windows_still_allow_windowless_recovery():
    windows = {1: window(22, "Tk", visible=False), 2: window(22, ""),
               3: window(23, "设备登录")}
    desktop = desktop_with(windows)
    events = []
    entries = [launcher.Process(22, str(launcher.BOT_EXE)),
               launcher.Process(23, r"C:\Other\WeileMahjongBot.exe")]
    desktop.strategy_healthy = lambda: True
    desktop.monotonic = lambda: 0
    desktop.processes = lambda: entries
    desktop.restore_panel = lambda hwnd: events.append(("restore", hwnd))

    def terminate(pid):
        events.append(("terminate", pid))
        entries[:] = [entry for entry in entries if entry.pid != pid]

    def start():
        events.append(("start", 24))
        entries.append(launcher.Process(24, str(launcher.BOT_EXE)))
        windows[4] = window(24, launcher.PANEL_TITLE)

    desktop.terminate_bot = terminate
    desktop.start_bot = start
    assert launcher.launch(desktop, existing_wait=0, startup_wait=0) == 4
    assert events == [("terminate", 22), ("start", 24), ("restore", 4)]


def test_prompt_appearing_at_final_process_refresh_is_preserved():
    windows = {}
    desktop = desktop_with(windows)
    scans = []
    desktop.strategy_healthy = lambda: True
    desktop.monotonic = lambda: 0

    def processes():
        scans.append(True)
        if len(scans) == 3:
            windows[12] = window(22, "客户端登录")
        return [launcher.Process(22, str(launcher.BOT_EXE))]

    desktop.processes = processes
    desktop.restore_panel = lambda hwnd: None
    desktop.start_bot = lambda: pytest.fail("the client already exists")
    desktop.terminate_bot = lambda pid: pytest.fail("the client just showed its dialog")
    assert launcher.launch(desktop, existing_wait=0) == 12


def test_transient_dialog_is_focused_without_installing_a_taskbar_relaunch_entry(monkeypatch):
    windows = {4: window(22, "设备登录"), 5: window(22, launcher.PANEL_TITLE)}
    desktop = desktop_with(windows)
    pinned, focused = [], []
    monkeypatch.setattr(launcher, "configure_taskbar_entry", pinned.append)
    desktop.kernel = SimpleNamespace(GetCurrentThreadId=lambda: 1)
    desktop.user.IsWindow = windows.__contains__
    desktop.user.GetForegroundWindow = lambda: 0
    desktop.user.ShowWindow = lambda *args: True
    desktop.user.SetWindowPos = lambda *args: True
    desktop.user.BringWindowToTop = lambda hwnd: True
    desktop.user.SetForegroundWindow = lambda hwnd: focused.append(hwnd) or True
    for hwnd in (4, 5):
        desktop.restore_panel(hwnd)
    assert focused == [4, 5]
    assert pinned == [5]
def test_current_start_script_and_reinstaller_resolve_to_updated_native_panel():
    root = Path(launcher.__file__).parent
    robot = (root / "启动机器人.bat").read_text(encoding="utf-8-sig")
    installer = (root / "install_shortcut.ps1").read_text(encoding="utf-8-sig")
    assert '"%~dp0launch_robot_v2.py"' in robot
    assert "launch_robot_v2.py" in installer
    assert "launch_robot.py" not in robot + installer

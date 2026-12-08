#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Quiet, single-instance entry point for the native Mahjong control panel.

Run with pythonw.exe for a console-free desktop shortcut. Importing this module
does not inspect, start, or terminate any process.
"""
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import hashlib
import json
import logging
import ntpath
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
BOT_EXE = HERE.parent / "解包" / "WeileMahjongBot" / "WeileMahjongBot.exe"
SRV = HERE / "live_advice" / "service_v4.py"
SRV_LOG = HERE / "srv_out.txt"
PANEL_TITLE = "麻将AI控制面板"
BASE_URL = "http://127.0.0.1:8100"
NO_WINDOW = 0x08000000
LOCK_NAME = "Local\\MahjongLauncher-" + hashlib.sha256(
    str(BOT_EXE).casefold().encode("utf-8")).hexdigest()[:24]
GUARD_LOCK_NAME = LOCK_NAME + "-token-guard"
LOG = logging.getLogger("mahjong.launcher")
TASKBAR_APP_ID = "MahjongAI.NativeControlPanel"
urlopen_local = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


class LauncherError(RuntimeError):
    pass


def configure_taskbar_entry(hwnd):
    """Route future taskbar pins/jump-list launches through this same launcher.

    pywin32 is optional: callers log failures without preventing panel recovery.
    Set the relaunch pair before the ID, as required by the Windows shell.
    """
    from win32com.propsys import propsys, pscon
    pythonw = find_python().with_name("pythonw.exe")
    if not pythonw.is_file():
        raise LauncherError("找不到 pythonw.exe，无法更新任务栏启动入口。")
    command = subprocess.list2cmdline([str(pythonw), str(HERE / "launch_robot.py")])
    store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
    for key, value in (
        (pscon.PKEY_AppUserModel_RelaunchCommand, command),
        (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, PANEL_TITLE),
        (pscon.PKEY_AppUserModel_RelaunchIconResource, str(HERE / "mahjong.ico") + ",0"),
        (pscon.PKEY_AppUserModel_ID, TASKBAR_APP_ID),
    ):
        store.SetValue(key, propsys.PROPVARIANTType(value))


@dataclass(frozen=True)
class Process:
    pid: int
    path: str


def same_path(left, right):
    def normalize(value):
        return ntpath.normpath(str(value).removeprefix("\\\\?\\")).casefold()
    return normalize(left) == normalize(right)


def service_healthy():
    try:
        with urlopen_local(BASE_URL + "/health", timeout=1) as response:
            payload = json.loads(response.read(65536))
            return response.status == 200 and isinstance(payload, dict) and payload.get("ok") == 1
    except (OSError, ValueError, TypeError):
        return False


def find_python():
    """Prefer the invoking interpreter; validate candidates without a console."""
    invoked = Path(sys.executable)
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    candidates = [invoked.with_name("python.exe"), invoked]
    candidates.extend(sorted((local / "Programs" / "Python").glob("Python3*/python.exe"), reverse=True))
    candidates.extend([Path(r"C:\Python312\python.exe"), shutil.which("python.exe")])
    checked = set()
    for candidate in candidates:
        if not candidate:
            continue
        candidate = Path(candidate)
        key = str(candidate).casefold()
        if key in checked or not candidate.is_file() or "windowsapps" in key:
            continue
        checked.add(key)
        try:
            result = subprocess.run(
                [str(candidate), "-c", "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=5)
            if result.returncode == 0:
                return candidate
        except (OSError, subprocess.TimeoutExpired):
            continue
    raise LauncherError("找不到可用的 Python 3.9 或更高版本，无法启动本地服务。")


def ensure_service(desktop, timeout=15):
    if desktop.healthy():
        return
    LOG.info("Starting local service on 8100")
    process = desktop.start_service()
    deadline = desktop.monotonic() + timeout
    while True:
        if desktop.healthy():
            return
        if process.poll() is not None:
            raise LauncherError("本地服务 8100 启动失败，请查看 srv_out.txt。")
        if desktop.monotonic() >= deadline:
            raise LauncherError("本地服务 8100 未在规定时间内就绪，请查看 srv_out.txt。")
        desktop.sleep(min(0.25, deadline - desktop.monotonic()))


def target_processes(desktop):
    return [process for process in desktop.processes() if same_path(process.path, BOT_EXE)]


def wait_for_panel(desktop, timeout):
    deadline = desktop.monotonic() + timeout
    while True:
        window = desktop.find_panel({p.pid for p in target_processes(desktop)})
        if window:
            return window
        if desktop.monotonic() >= deadline:
            return None
        desktop.sleep(min(0.25, deadline - desktop.monotonic()))


def launch(desktop, existing_wait=15, startup_wait=45, service_wait=15):
    """Service readiness precedes any bot changes; only exact-path PIDs qualify."""
    ensure_service(desktop, service_wait)
    existing = target_processes(desktop)
    if existing:
        LOG.info("Checking existing bot PIDs: %s", [p.pid for p in existing])
        window = wait_for_panel(desktop, existing_wait)
        if window:
            desktop.restore_panel(window)
            LOG.info("Restored existing panel hwnd=%s", window)
            return window
        # Refresh before recovery: the PyInstaller child may have changed.
        stale = target_processes(desktop)
        window = desktop.find_panel({p.pid for p in stale})
        if window:
            desktop.restore_panel(window)
            return window
        for process in stale:
            LOG.warning("Recovering windowless bot PID %s", process.pid)
            desktop.terminate_bot(process.pid)
        if target_processes(desktop):
            raise LauncherError("无窗口的机器人进程尚未退出，未重复启动。请查看 launcher.log。")
    desktop.ensure_token_guard()
    desktop.start_bot()
    window = wait_for_panel(desktop, startup_wait)
    if not window:
        raise LauncherError("机器人未显示“麻将AI控制面板”。请查看 launcher.log 和机器人的 logs/weile-bot.log。")
    desktop.restore_panel(window)
    LOG.info("Opened native panel hwnd=%s", window)
    return window


def kernel32():
    dll = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "CreateMutexW": ([ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE),
        "WaitForSingleObject": ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
        "ReleaseMutex": ([wintypes.HANDLE], wintypes.BOOL),
        "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
        "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
        "QueryFullProcessImageNameW": ([wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                        ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
        "TerminateProcess": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
        "CreateToolhelp32Snapshot": ([wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE),
        "GetCurrentThreadId": ([], wintypes.DWORD),
    }
    for name, (args, result) in signatures.items():
        function = getattr(dll, name)
        function.argtypes, function.restype = args, result
    return dll


class InstanceLock:
    """A kernel-owned mutex is released even after a launcher crash."""
    def __init__(self, name=LOCK_NAME, timeout_ms=120000):
        self.name, self.timeout_ms = name, timeout_ms
        self.handle = None

    def __enter__(self):
        self.kernel = kernel32()
        self.handle = self.kernel.CreateMutexW(None, False, self.name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        result = self.kernel.WaitForSingleObject(self.handle, self.timeout_ms)
        if result not in (0, 0x80):  # Acquired or abandoned by a dead process.
            self.kernel.CloseHandle(self.handle)
            self.handle = None
            raise LauncherError("另一个启动任务仍在处理中，请稍候再打开。")
        return self

    def __exit__(self, *exc):
        if self.handle:
            self.kernel.ReleaseMutex(self.handle)
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


class WindowsDesktop:
    monotonic = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
    healthy = staticmethod(service_healthy)

    def __init__(self):
        if os.name != "nt":
            raise LauncherError("此启动器需要 Windows。")
        self.kernel = kernel32()
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.enum_callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        signatures = {
            "EnumWindows": ([self.enum_callback_type, wintypes.LPARAM], wintypes.BOOL),
            "GetWindowTextLengthW": ([wintypes.HWND], ctypes.c_int),
            "GetWindowTextW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetWindowThreadProcessId": ([wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            "GetForegroundWindow": ([], wintypes.HWND),
            "IsWindow": ([wintypes.HWND], wintypes.BOOL),
            "ShowWindow": ([wintypes.HWND, ctypes.c_int], wintypes.BOOL),
            "SetForegroundWindow": ([wintypes.HWND], wintypes.BOOL),
            "BringWindowToTop": ([wintypes.HWND], wintypes.BOOL),
            "AttachThreadInput": ([wintypes.DWORD, wintypes.DWORD, wintypes.BOOL], wintypes.BOOL),
            "SetWindowPos": ([wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT], wintypes.BOOL),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.user, name)
            function.argtypes, function.restype = args, result

    def _process_path(self, handle):
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if self.kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return buffer.value
        return None

    def processes(self):
        first, next_process = self.kernel.Process32FirstW, self.kernel.Process32NextW
        for function in (first, next_process):
            function.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            function.restype = wintypes.BOOL
        snapshot = self.kernel.CreateToolhelp32Snapshot(0x00000002, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        result = []
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            has_entry = first(snapshot, ctypes.byref(entry))
            while has_entry:
                if entry.szExeFile.casefold() == BOT_EXE.name.casefold():
                    handle = self.kernel.OpenProcess(0x1000, False, entry.th32ProcessID)
                    if handle:
                        try:
                            path = self._process_path(handle)
                            if path:
                                result.append(Process(entry.th32ProcessID, path))
                        finally:
                            self.kernel.CloseHandle(handle)
                has_entry = next_process(snapshot, ctypes.byref(entry))
        finally:
            self.kernel.CloseHandle(snapshot)
        return result

    def find_panel(self, pids):
        if not pids:
            return None
        matches = []

        @self.enum_callback_type
        def callback(hwnd, _):
            pid = wintypes.DWORD()
            self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                length = self.user.GetWindowTextLengthW(hwnd)
                if length:
                    title = ctypes.create_unicode_buffer(length + 1)
                    self.user.GetWindowTextW(hwnd, title, length + 1)
                    # EnumWindows includes hidden/minimized windows. A Tk helper
                    # or single-instance message window is not the real panel.
                    if title.value == PANEL_TITLE:
                        matches.append(hwnd)
            return True

        if not self.user.EnumWindows(callback, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        return matches[0] if matches else None

    def restore_panel(self, hwnd):
        try:
            configure_taskbar_entry(hwnd)
        except Exception:
            LOG.warning("Could not update taskbar relaunch properties", exc_info=True)
        if not self.user.IsWindow(hwnd):
            raise LauncherError("控制面板刚刚关闭，请重新打开启动器。")
        self.user.ShowWindow(hwnd, 9)  # SW_RESTORE: also unhides a hidden panel.
        self.user.ShowWindow(hwnd, 5)  # SW_SHOW
        foreground = self.user.GetForegroundWindow()
        current_thread = self.kernel.GetCurrentThreadId()
        foreground_thread = self.user.GetWindowThreadProcessId(foreground, None) if foreground else 0
        attached = False
        try:
            if foreground_thread and foreground_thread != current_thread:
                attached = bool(self.user.AttachThreadInput(current_thread, foreground_thread, True))
            # A transient topmost change brings the window out from under other
            # applications without leaving it permanently always-on-top.
            self.user.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0043)
            self.user.SetWindowPos(hwnd, wintypes.HWND(-2), 0, 0, 0, 0, 0x0043)
            self.user.BringWindowToTop(hwnd)
            if not self.user.SetForegroundWindow(hwnd):
                LOG.warning("Windows did not grant foreground focus to hwnd=%s", hwnd)
        finally:
            if attached:
                self.user.AttachThreadInput(current_thread, foreground_thread, False)

    def terminate_bot(self, pid):
        # Revalidate using the SAME open handle used for termination. PID reuse
        # cannot cause an unrelated executable to be terminated.
        handle = self.kernel.OpenProcess(0x1000 | 0x0001 | 0x100000, False, pid)
        if not handle:
            error = ctypes.get_last_error()
            if error == 87:  # Process already exited.
                return
            raise LauncherError("无法结束无窗口的机器人进程 %s（Windows 错误 %s）。" % (pid, error))
        try:
            if not same_path(self._process_path(handle) or "", BOT_EXE):
                raise LauncherError("进程 %s 路径无法确认，已取消结束操作。" % pid)
            if not self.kernel.TerminateProcess(handle, 1):
                if self.kernel.WaitForSingleObject(handle, 0) != 0:
                    raise ctypes.WinError(ctypes.get_last_error())
            if self.kernel.WaitForSingleObject(handle, 5000) != 0:
                raise LauncherError("机器人进程 %s 未及时退出。" % pid)
        finally:
            self.kernel.CloseHandle(handle)

    def start_service(self):
        if not SRV.is_file():
            raise LauncherError("找不到服务脚本：%s" % SRV)
        python = find_python()
        environment = os.environ.copy()
        environment["PYTHONIOENCODING"] = "utf-8"
        with SRV_LOG.open("ab") as output:
            return subprocess.Popen(
                [str(python), "-u", str(SRV), "--port", "8100"], cwd=str(HERE),
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                creationflags=NO_WINDOW, env=environment)

    def start_bot(self):
        if not BOT_EXE.is_file():
            raise LauncherError("找不到机器人程序：%s" % BOT_EXE)
        return subprocess.Popen(
            [str(BOT_EXE), "--mode", "window", "--remote-decide",
             "--remote-decide-url", BASE_URL, "--hook-offset-server", BASE_URL + "/hook-offsets",
             "--ai-mode", "solo", "--no-session-grab", "--no-collect-mismatch", "--no-save-capture"],
            cwd=str(BOT_EXE.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)

    def ensure_token_guard(self):
        # Keep the existing guard's behavior; no new activation/token scheme.
        import token_guard
        token_guard.ensure_token()
        guard = HERE / "token_guard.py"
        try:
            command = ('Get-CimInstance Win32_Process -Filter '
                       '"Name=\'python.exe\' OR Name=\'pythonw.exe\'" | '
                       'Select-Object -ExpandProperty CommandLine | ConvertTo-Json -Compress')
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True, errors="replace", timeout=8, creationflags=NO_WINDOW)
            commands = json.loads(result.stdout or "[]")
            if isinstance(commands, str):
                commands = [commands]
            for command_line in commands or []:
                if not isinstance(command_line, str):
                    continue
                line = command_line.casefold()
                if str(guard).casefold() in line or (
                        str(HERE / "launch_robot.py").casefold() in line and "--guard" in line):
                    return
        except (OSError, ValueError, subprocess.TimeoutExpired):
            LOG.warning("Could not inspect legacy token guard; wrapper mutex prevents duplicate wrappers")
        with (HERE / "token_guard.log").open("ab") as output:
            subprocess.Popen(
                [str(find_python()), str(HERE / "launch_robot.py"), "--guard"], cwd=str(HERE),
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, creationflags=NO_WINDOW)


def main():
    try:
        logging.basicConfig(filename=str(HERE / "launcher.log"), encoding="utf-8",
                            level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        if "--guard" in sys.argv:
            try:
                with InstanceLock(GUARD_LOCK_NAME, timeout_ms=0):
                    import token_guard
                    return token_guard.main()
            except LauncherError:
                return 0
        LOG.info("Launcher requested")
        with InstanceLock():
            if not BOT_EXE.is_file():
                raise LauncherError("找不到机器人程序：%s" % BOT_EXE)
            launch(WindowsDesktop())
        return 0
    except Exception as error:
        LOG.exception("Launcher failed")
        message = "启动失败：\n%s\n\n详细信息：%s" % (error, HERE / "launcher.log")
        if os.name == "nt":
            ctypes.windll.user32.MessageBoxW(None, message, "麻将机器人启动器", 0x10)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

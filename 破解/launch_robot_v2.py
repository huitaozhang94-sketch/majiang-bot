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
BOT_EXE = HERE / "runtime" / "normal-login" / "WeileMahjongBot.exe"
PANEL_TITLE = "麻将AI控制面板"
# 本地决策服务（免联网校验）。原远程地址 license.3xyou.club 不可用，
# 全部改指本机 8100，避免弹卡密。
LOCAL_SERVICE = "http://127.0.0.1:8100"
LICENSE_SERVER = LOCAL_SERVICE + "/license/verifyDevice"
APPLY_LICENSE_URL = LOCAL_SERVICE + "/license/applyLicense"
HOOK_OFFSET_URL = LOCAL_SERVICE + "/hook-offsets"


# ---------------- 令牌自愈 ----------------
# main.py 的 _ensure_device_token() 逻辑（反编译确认）：
#     tok = _stored_device_token()          # 读 data/.device_token
#     if tok and _refresh_device_token(...):   → 续期成功，直接进主界面
#     ...（token 不存在时，一次网络都不发，直接弹卡密）
# 所以只要保证启动前该文件存在，配合本地 8100 的 /license/refresh，永不弹窗。
TOKEN_RELATIVE = ("data", ".device_token")
TOKEN_FALLBACK = b"LOCAL-TESTTOKEN\r\n"


def ensure_device_token(bot_dir=None):
    """保证 data/.device_token 存在，缺失则用设备指纹派生一个稳定值。"""
    import hashlib
    bot_dir = bot_dir or BOT_EXE.parent
    data_dir = bot_dir / "data"
    token = data_dir / ".device_token"
    backup = data_dir / ".device_token.bak"
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        if token.is_file() and token.stat().st_size > 0:
            return token
        # 优先复用备份
        if backup.is_file() and backup.stat().st_size > 0:
            token.write_bytes(backup.read_bytes())
            LOG.info("device_token 已从备份恢复")
            return token
        # 用设备指纹派生（换设备/换网卡都能得到稳定值）
        fp = ""
        try:
            import mahjong_license as _ml  # 同目录 _internal 里的 shim
            fp = _ml.get_device_id() or ""
        except Exception:
            fp = ""
        if not fp:
            fp = hashlib.sha256(
                (__import__("socket").gethostname() + str(id(bot_dir))).encode()
            ).hexdigest()
        val = ("LOCAL-" + fp[:48] + "\r\n").encode()
        token.write_bytes(val)
        backup.write_bytes(val)
        LOG.info("device_token 已生成: %s...", val[:24])
        return token
    except Exception as error:
        LOG.warning("device_token 自愈失败: %s", error)
        return None

STRATEGY_URL = "http://127.0.0.1:8102"
STRATEGY_SCRIPT = HERE / "live_advice" / "strategy_endpoint.py"
STRATEGY_LOG = HERE / "strategy_out.txt"
# 原生机器人命令行写死连 8100（local_service + hook-offsets），
# 因此必须有一个 8100 服务对机器人应答，并把决策代理到 8102 冻结策略包。
BRIDGE_URL = "http://127.0.0.1:8100"
BRIDGE_SCRIPT = HERE / "bridge_8100.py"
BRIDGE_LOG = HERE / "bridge_8100.log"
NO_WINDOW = 0x08000000
LOCK_NAME = "Local\\MahjongLauncher-" + hashlib.sha256(
    str(BOT_EXE).casefold().encode("utf-8")).hexdigest()[:24]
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
    command = subprocess.list2cmdline([str(pythonw), str(HERE / "launch_robot_v2.py")])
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


def strategy_healthy():
    try:
        with urlopen_local(STRATEGY_URL + "/health", timeout=1) as response:
            payload = json.loads(response.read(65536))
            return (response.status == 200 and isinstance(payload, dict) and payload.get("ok") == 1
                    and payload.get("service") == "mahjong-strategy")
    except (OSError, ValueError, TypeError):
        return False


def bridge_healthy():
    try:
        with urlopen_local(BRIDGE_URL + "/health", timeout=1) as response:
            payload = json.loads(response.read(65536))
            return (response.status == 200 and isinstance(payload, dict)
                    and payload.get("ok") == 1 and payload.get("service") == "mahjong-bridge")
    except (OSError, ValueError, TypeError):
        return False


def find_python():
    """Prefer the invoking interpreter; validate candidates without a console."""
    invoked = Path(sys.executable)
    local = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    candidates = [invoked.with_name("python.exe"), invoked]
    candidates.extend([HERE / "py312" / "python.exe", Path.home() / ".cache" /
        "codex-runtimes" / "codex-primary-runtime" / "dependencies" / "python" / "python.exe"])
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
                [str(candidate), "-c", "import sys; import numpy; sys.exit(0 if sys.version_info >= (3, 9) else 1)"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=5)
            if result.returncode == 0:
                return candidate
        except (OSError, subprocess.TimeoutExpired):
            continue
    raise LauncherError("找不到带 numpy 的 Python 3.9 或更高版本，无法启动本地服务。")


def ensure_strategy(desktop, timeout=15):
    if desktop.strategy_healthy():
        return
    LOG.info("Starting local strategy service on 8102")
    process = desktop.start_strategy()
    deadline = desktop.monotonic() + timeout
    while True:
        if desktop.strategy_healthy():
            return
        if process.poll() is not None:
            raise LauncherError(f"出牌服务 8102 启动失败，请查看 {STRATEGY_LOG.name}。")
        if desktop.monotonic() >= deadline:
            raise LauncherError(f"出牌服务 8102 未在规定时间内就绪，请查看 {STRATEGY_LOG.name}。")
        desktop.sleep(min(0.25, deadline - desktop.monotonic()))


def ensure_bridge(desktop, timeout=15):
    if desktop.bridge_healthy():
        return
    LOG.info("Starting 8100 bridge service")
    process = desktop.start_bridge()
    deadline = desktop.monotonic() + timeout
    while True:
        if desktop.bridge_healthy():
            return
        if process.poll() is not None:
            raise LauncherError(f"桥接服务 8100 启动失败，请查看 {BRIDGE_LOG.name}。")
        if desktop.monotonic() >= deadline:
            raise LauncherError(f"桥接服务 8100 未在规定时间内就绪，请查看 {BRIDGE_LOG.name}。")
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
    ensure_strategy(desktop, service_wait)
    ensure_bridge(desktop, service_wait)
    existing = target_processes(desktop)
    if existing:
        LOG.info("Checking existing bot PIDs: %s", [p.pid for p in existing])
        window = wait_for_panel(desktop, existing_wait)
        if window:
            desktop.restore_panel(window)
            LOG.info("Restored existing client window hwnd=%s", window)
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
    desktop.start_bot()
    window = wait_for_panel(desktop, startup_wait)
    if not window:
        raise LauncherError("机器人未显示控制面板或登录窗口。请查看 launcher.log 和机器人的 logs/weile-bot.log。")
    desktop.restore_panel(window)
    LOG.info("Opened native client window hwnd=%s", window)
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
    strategy_healthy = staticmethod(strategy_healthy)
    bridge_healthy = staticmethod(bridge_healthy)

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
            "GetClassNameW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetWindowThreadProcessId": ([wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            "GetForegroundWindow": ([], wintypes.HWND),
            "IsWindow": ([wintypes.HWND], wintypes.BOOL),
            "IsWindowEnabled": ([wintypes.HWND], wintypes.BOOL),
            "IsWindowVisible": ([wintypes.HWND], wintypes.BOOL),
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

    def _window_title(self, hwnd):
        length = self.user.GetWindowTextLengthW(hwnd)
        if not length:
            return ""
        title = ctypes.create_unicode_buffer(length + 1)
        self.user.GetWindowTextW(hwnd, title, len(title))
        return title.value

    def find_panel(self, pids):
        """Find an interactive main panel, client dialog, or restorable panel."""
        if not pids:
            return None
        panels, dialogs, inactive_panels = [], [], []

        @self.enum_callback_type
        def callback(hwnd, _):
            pid = wintypes.DWORD()
            self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value not in pids:
                return True
            title = self._window_title(hwnd)
            interactive = self.user.IsWindowVisible(hwnd) and self.user.IsWindowEnabled(hwnd)
            if title == PANEL_TITLE:
                (panels if interactive else inactive_panels).append(hwnd)
            elif interactive:
                # Tk may supply its own title. Native dialogs may have no caption.
                if title.strip():
                    dialogs.append(hwnd)
                else:
                    cls = ctypes.create_unicode_buffer(256)
                    self.user.GetClassNameW(hwnd, cls, len(cls))
                    if cls.value == "#32770":
                        dialogs.append(hwnd)
            return True

        if not self.user.EnumWindows(callback, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        matches = panels or dialogs or inactive_panels
        return matches[0] if matches else None

    def restore_panel(self, hwnd):
        if not self.user.IsWindow(hwnd):
            raise LauncherError("机器人窗口刚刚关闭，请重新打开启动器。")
        if self._window_title(hwnd) == PANEL_TITLE:
            try:
                configure_taskbar_entry(hwnd)
            except Exception:
                LOG.warning("Could not update taskbar relaunch properties", exc_info=True)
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

    def start_strategy(self):
        if not STRATEGY_SCRIPT.is_file():
            raise LauncherError("找不到出牌服务脚本：%s" % STRATEGY_SCRIPT)
        python = find_python()
        environment = os.environ.copy()
        environment["PYTHONIOENCODING"] = "utf-8"
        with STRATEGY_LOG.open("ab") as output:
            return subprocess.Popen(
                [str(python), "-u", str(STRATEGY_SCRIPT), "--port", "8102"], cwd=str(HERE),
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                creationflags=NO_WINDOW, env=environment)

    def start_bridge(self):
        if not BRIDGE_SCRIPT.is_file():
            raise LauncherError("找不到桥接服务脚本：%s" % BRIDGE_SCRIPT)
        python = find_python()
        environment = os.environ.copy()
        environment["PYTHONIOENCODING"] = "utf-8"
        with BRIDGE_LOG.open("ab") as output:
            return subprocess.Popen(
                [str(python), "-u", str(BRIDGE_SCRIPT), "--port", "8100",
                 "--strategy", STRATEGY_URL], cwd=str(HERE),
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                creationflags=NO_WINDOW, env=environment)

    def start_bot(self):
        if not BOT_EXE.is_file():
            raise LauncherError("找不到机器人程序：%s" % BOT_EXE)
        ensure_device_token(BOT_EXE.parent)
        import ssl_capture
        transport = ssl_capture.select_transport(ssl_capture.list_containers(), network_only=True)
        decoder_args = ["--decoder-pid", str(transport["pid"])] if transport else []
        LOG.info("Decoder transport: %s", transport or "waiting for WeChat NetworkService with flue.dll")
        return subprocess.Popen(
            [str(BOT_EXE), "--mode", "window", "--remote-decide",
             "--remote-decide-url", LOCAL_SERVICE,
             "--hook-offset-server", HOOK_OFFSET_URL,
             "--ai-mode", "solo", "--no-session-grab", "--no-collect-mismatch", "--no-save-capture"] + decoder_args,
            cwd=str(BOT_EXE.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW,
            env=dict(os.environ, MAHJONG_LOCAL_ADVICE_AFTER_NATIVE="1"))


def main():
    # Desktop and taskbar shortcuts launch with no arguments. A retired helper
    # invocation should exit quietly instead of unexpectedly opening the panel.
    if len(sys.argv) != 1:
        return 2
    try:
        logging.basicConfig(filename=str(HERE / "launcher.log"), encoding="utf-8",
                            level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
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

# -*- coding: utf-8 -*-
"""
tray.py — 纯 ctypes 实现系统托盘图标 + 全局热键，零第三方依赖

为什么不用任务栏：
    Windows 11 的任务栏由 XAML 渲染。python.exe 创建的 Tk 窗口，
    即使设了 WS_EX_APPWINDOW、即使 ITaskbarList::AddTab 返回 S_OK，
    explorer 仍会把它归到"未注册 AUMID"的隐式组里，按钮不生成。
    这是 shell 的固有行为，改窗口样式无法绕过。

    托盘图标走的是 Shell_NotifyIcon，完全不经过任务栏分组逻辑，
    100% 会出现，且图标常驻右下角，点击即唤醒面板。这是唯一可靠的路。

对外接口：
    Tray(on_left_click, on_menu_action, tooltip)
        on_left_click()          左键单击 / 双击
        on_menu_action(str)      菜单项 id
        tooltip                  str
    tray.run_thread()            起消息线程（非阻塞）
    tray.update_tip(str)         更新悬浮提示
    tray.quit()                  移除图标并退出线程
"""
import ctypes
import ctypes.wintypes as wt
import threading

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_COMMAND = 0x0111
WM_HOTKEY = 0x0312
WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x01, 0x02, 0x04, 0x10
NIIF_INFO = 0x0001

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
TPM_LEFTALIGN = 0x0000
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100

MOD_ALT, MOD_CONTROL, MOD_SHIFT = 0x0001, 0x0002, 0x0004
MOD_NOREPEAT = 0x4000

IDI_APPLICATION = 32512
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", wt.HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wt.HICON),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT),
        ("lpfnWndProc", ctypes.c_void_p),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_void_p, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

# DefWindowProcW 必须显式声明签名，否则 LPARAM 高位被当成 Python int 溢出
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_void_p

user32.TrackPopupMenu.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.HWND, ctypes.c_void_p]
user32.TrackPopupMenu.restype = wt.UINT

user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p]
user32.CreateWindowExW.restype = wt.HWND

user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wt.ATOM

user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, wt.WPARAM, wt.LPCWSTR]
user32.AppendMenuW.restype = wt.BOOL
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.LoadIconW.restype = wt.HICON
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT,
                              ctypes.c_int, ctypes.c_int, wt.UINT]
user32.LoadImageW.restype = wt.HANDLE
user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageW.restype = wt.LPARAM

shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wt.BOOL


class Tray(object):
    def __init__(self, on_left_click=None, on_menu_action=None, tooltip="麻将AI控制面板"):
        self.on_left_click = on_left_click or (lambda: None)
        self.on_menu_action = on_menu_action or (lambda x: None)
        self.tooltip = tooltip

        self._hwnd = None
        self._tid = None
        self._icon = None
        self._wndproc_ref = None      # 必须持有引用，否则回调被 GC
        self._thread = None
        self._ready = threading.Event()
        self._hotkeys = {}

        self.menu_items = [
            ("show", "显示面板"),
            ("startbot", "启动机器人"),
            ("restart", "重启机器人"),
            ("game", "拉起游戏窗口"),
            ("log", "打开日志目录"),
            ("---", None),
            ("quit", "退出面板"),
        ]

    # ---------- 内部 ----------
    def _handle(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_TRAY:
                low = lp & 0xFFFF
                if low in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self.on_left_click()
                    return 0
                if low in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._popup(hwnd)
                    return 0
            elif msg == WM_HOTKEY:
                act = self._hotkeys.get(int(wp))
                if act:
                    self.on_menu_action(act)
                return 0
            elif msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return None
        except Exception:
            pass
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _popup(self, hwnd):
        hmenu = user32.CreatePopupMenu()
        ids = {}
        idx = 1
        for mid, label in self.menu_items:
            if label is None:
                user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
            else:
                user32.AppendMenuW(hmenu, MF_STRING, idx, label)
                ids[idx] = mid
                idx += 1
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        # 必须有前台窗口，菜单才不自动消失
        user32.SetForegroundWindow(hwnd)
        cmd = user32.TrackPopupMenu(
            hmenu, TPM_LEFTALIGN | TPM_RIGHTBUTTON | TPM_RETURNCMD,
            pt.x, pt.y, 0, hwnd, None)
        user32.PostMessageW(hwnd, 0x0000, 0, 0)   # WM_NULL，修 TrackPopupMenu 的已知 bug
        user32.DestroyMenu(hmenu)
        if cmd in ids:
            self.on_menu_action(ids[cmd])

    def _load_icon(self):
        """优先用工作区里的 ico，没有就用系统默认图标"""
        import os
        here = os.path.dirname(os.path.abspath(__file__))
        for name in ("mahjong.ico", "tray.ico", "icon.ico"):
            p = os.path.join(here, name)
            if os.path.exists(p):
                h = user32.LoadImageW(None, p, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
                if h:
                    return h
        return user32.LoadIconW(None, ctypes.cast(ctypes.c_void_p(IDI_APPLICATION), wt.LPCWSTR))

    def _thread_main(self):
        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "ZhuDongTrayWnd"
        self._wndproc_ref = WNDPROC(self._handle)

        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = ctypes.cast(self._wndproc_ref, ctypes.c_void_p)
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hinst
        wc.hIcon = 0
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = cls_name

        atom = user32.RegisterClassW(ctypes.byref(wc))
        if not atom:
            self._ready.set()
            return

        hwnd = user32.CreateWindowExW(
            0, cls_name, "ZhuDongTray", 0, 0, 0, 0, 0, None, None, hinst, None)
        if not hwnd:
            self._ready.set()
            return
        self._hwnd = hwnd
        self._tid = kernel32.GetCurrentThreadId()

        self._icon = self._load_icon()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._icon
        nid.szTip = self.tooltip[:127]
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._nid = nid

        # 热键：Ctrl+Alt+M 面板，Ctrl+Alt+G 游戏，Ctrl+Alt+R 重启
        for act, vk in (("show", 0x4D), ("game", 0x47), ("restart", 0x52)):
            if user32.RegisterHotKey(hwnd, hash(act) & 0xBFFF or 1,
                                     MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
                self._hotkeys[hash(act) & 0xBFFF or 1] = act

        self._ready.set()

        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        try:
            shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        except Exception:
            pass

    # ---------- 对外 ----------
    def run_thread(self, timeout=3.0):
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return bool(self._hwnd)

    def update_tip(self, text):
        if not self._hwnd or not getattr(self, "_nid", None):
            return
        self.tooltip = text[:127]
        self._nid.szTip = self.tooltip
        self._nid.uFlags = NIF_TIP
        try:
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))
        except Exception:
            pass

    def notify(self, title, text):
        """气泡提示（Win10/11 会显示成通知）"""
        if not self._hwnd or not getattr(self, "_nid", None):
            return
        self._nid.uFlags = NIF_INFO
        self._nid.szInfo = text[:255]
        self._nid.szInfoTitle = title[:63]
        self._nid.dwInfoFlags = NIIF_INFO
        try:
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))
        except Exception:
            pass

    def quit(self):
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
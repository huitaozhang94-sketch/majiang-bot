# -*- coding: utf-8 -*-
"""
taskbar_fix.py — 把窗口强行塞进任务栏，并置顶/还原

为什么需要它：
    panel.py 由 python.exe 启动，tkinter 顶层窗口默认继承 python.exe 的
    AppUserModelID。Windows 11 任务栏按 AUMID 分组，所有 python 窗口被折叠成
    一个无标题的通用 Python 图标，看起来就像"任务栏里没有这个程序"。
    再叠加部分机器上 tk 窗口没带 WS_EX_APPWINDOW，连按钮都不生成。

用法：
    python taskbar_fix.py                   # 自动找「微乐家乡麻将」+「麻将AI控制面板」
    python taskbar_fix.py 462916            # 只处理指定 hwnd
    python taskbar_fix.py --list            # 只列出候选窗口
"""
import ctypes
import ctypes.wintypes as wt
import sys
import time

u = ctypes.WinDLL("user32", use_last_error=True)
sh = ctypes.WinDLL("shell32", use_last_error=True)

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOPMOST = 0x00000008
SW_RESTORE = 9
SW_SHOW = 5
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040

TARGETS = ("微乐家乡麻将", "麻将AI控制面板", "微乐")


def enable_dpi():
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)   # PER_MONITOR_AWARE
    except Exception:
        try:
            u.SetProcessDPIAware()
        except Exception:
            pass


def set_aumid(appid):
    """给当前进程设独立 AppUserModelID，任务栏才认成独立应用"""
    try:
        sh.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(appid))
        return True
    except Exception:
        return False


def enum_windows():
    rows = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, l):
        n = u.GetWindowTextLengthW(h)
        if n:
            b = ctypes.create_unicode_buffer(n + 2)
            u.GetWindowTextW(h, b, n + 2)
            title = b.value
        else:
            title = ""
        cls = ctypes.create_unicode_buffer(256)
        u.GetClassNameW(h, cls, 256)
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        r = wt.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        rows.append({
            "hwnd": h, "title": title, "cls": cls.value, "pid": pid.value,
            "visible": bool(u.IsWindowVisible(h)),
            "iconic": bool(u.IsIconic(h)),
            "rect": (r.left, r.top, r.right, r.bottom),
        })
        return True

    u.EnumWindows(cb, 0)
    return rows


def find_targets():
    out = []
    for w in enum_windows():
        t = w["title"]
        if not t or not w["visible"]:
            continue
        if any(k in t for k in TARGETS):
            out.append(w)
    return out


def force_taskbar(hwnd, topmost=False):
    """关键三步：去 TOOLWINDOW → 加 APPWINDOW → 隐藏再显示，逼 explorer 重建按钮"""
    st = u.GetWindowLongW(hwnd, GWL_STYLE)
    ex = u.GetWindowLongW(hwnd, GWL_EXSTYLE)

    new_ex = ex & ~WS_EX_TOOLWINDOW | WS_EX_APPWINDOW
    if topmost:
        new_ex |= WS_EX_TOPMOST
    u.SetWindowLongW(hwnd, GWL_EXSTYLE, new_ex & 0xFFFFFFFF)

    # 还原（最小化状态的窗口必须有这一步，否则仍是屏幕外虚框）
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.15)

    # 隐藏 → 显示：这是让任务栏重新计算按钮的唯一可靠办法
    u.ShowWindow(hwnd, 0)          # SW_HIDE
    time.sleep(0.12)
    u.ShowWindow(hwnd, SW_SHOW)
    u.ShowWindow(hwnd, SW_RESTORE)

    # 尺寸兜底：如果跑到屏幕外，拉回主屏
    r = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    sw = u.GetSystemMetrics(0)
    shh = u.GetSystemMetrics(1)
    if r.right < 50 or r.bottom < 50 or r.left > sw - 50 or r.top > shh - 50 \
            or r.left < -8000 or r.top < -8000:
        u.MoveWindow(hwnd, 40, 40, max(600, sw // 2), max(400, shh - 160), True)

    if topmost:
        u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                       SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    return new_ex


def bring_front(hwnd):
    """抢前台：AttachThreadInput 绕过前台锁"""
    fg = u.GetForegroundWindow()
    tid_fg = u.GetWindowThreadProcessId(fg, None)
    tid_me = ctypes.WinDLL("kernel32").GetCurrentThreadId()
    attached = False
    if tid_fg and tid_fg != tid_me:
        attached = bool(u.AttachThreadInput(tid_me, tid_fg, True))
    try:
        u.BringWindowToTop(hwnd)
        u.SetForegroundWindow(hwnd)
        u.SetFocus(hwnd)
    finally:
        if attached:
            u.AttachThreadInput(tid_me, tid_fg, False)


def main():
    enable_dpi()

    if "--list" in sys.argv:
        for w in enum_windows():
            if w["visible"] and w["title"]:
                print("hwnd=%-9d pid=%-6d iconic=%-5s %-22s %s"
                      % (w["hwnd"], w["pid"], w["iconic"], w["cls"], w["title"]))
        return

    explicit = [a for a in sys.argv[1:] if a.isdigit()]
    if explicit:
        targets = [{"hwnd": int(a), "title": "", "pid": 0, "cls": "", "rect": (0, 0, 0, 0)}
                   for a in explicit]
    else:
        targets = find_targets()

    if not targets:
        print("[X] 没找到目标窗口。用 --list 看当前有哪些窗口")
        return

    # 只在自身进程设 AUMID；对别人的进程无效，但仍把窗口样式改对
    set_aumid("ZhuDong.Mahjong.Panel")

    for t in targets:
        h = t["hwnd"]
        if not u.IsWindow(h):
            print("[X] hwnd=%s 窗口已失效" % h)
            continue
        force_taskbar(h, topmost=False)
        bring_front(h)
        r = wt.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        ex = u.GetWindowLongW(h, GWL_EXSTYLE)
        print("[OK] hwnd=%-9d %-18s rect=(%d,%d,%d,%d) APPWINDOW=%s"
              % (h, t["title"] or t["cls"], r.left, r.top, r.right, r.bottom,
                 bool(ex & WS_EX_APPWINDOW)))

    print("\n提示：任务栏现在应该出现独立按钮。若仍归在 python 图标下，")
    print("      说明是 explorer 缓存 —— 执行 taskkill /F /IM explorer.exe && start explorer")


if __name__ == "__main__":
    main()
# -*- coding: utf-8 -*-
"""
tb_add.py — 用 ITaskbarList 强行给指定 hwnd 建任务栏按钮

ITaskbarList::AddTab 是唯一能绕过 AppUserModelID 分组缓存的办法：
    它在 explorer 的任务栏按钮表里直接插一条记录，不依赖窗口样式、
    不依赖 DLL 的 AUMID、也不需要重启 explorer。

ITaskbarList vtable（IUnknown 3 个方法之后）：
    3 HrInit
    4 AddTab(HWND)
    5 DeleteTab(HWND)
    6 ActivateTab(HWND)
    7 SetActiveAlt(HWND)
CLSID_TaskbarList  = {56FDF344-FD6D-11d0-958A-006097C9A090}
IID_ITaskbarList   = {56FDF342-FD6D-11d0-958A-006097C9A090}
"""
import ctypes
import ctypes.wintypes as wt
import sys
import uuid

ole32 = ctypes.oledll.ole32
u = ctypes.WinDLL("user32")


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]


def guid(s):
    x = uuid.UUID(s)
    g = GUID()
    g.Data1 = x.time_low
    g.Data2 = x.time_mid
    g.Data3 = x.time_hi_version
    for i in range(8):
        g.Data4[i] = x.bytes[8 + i]
    return g


CLSID_TaskbarList = guid("{56FDF344-FD6D-11d0-958A-006097C9A090}")
IID_ITaskbarList = guid("{56FDF342-FD6D-11d0-958A-006097C9A090}")
CLSCTX_INPROC_SERVER = 1


def make_taskbar():
    ole32.CoInitialize(None)
    p = ctypes.c_void_p()
    ole32.CoCreateInstance(ctypes.byref(CLSID_TaskbarList), None,
                           CLSCTX_INPROC_SERVER, ctypes.byref(IID_ITaskbarList),
                           ctypes.byref(p))
    if not p.value:
        raise RuntimeError("CoCreateInstance 返回空指针")
    vt = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]

    def at(i, *argtypes):
        proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
        return proto(vt[i])

    api = {
        "HrInit": at(3),
        "AddTab": at(4, wt.HWND),
        "DeleteTab": at(5, wt.HWND),
        "ActivateTab": at(6, wt.HWND),
        "SetActiveAlt": at(7, wt.HWND),
    }
    api["HrInit"](p)
    api["_ptr"] = p
    return api


def enum_titled():
    rows = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(h, l):
        n = u.GetWindowTextLengthW(h)
        if n and u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(n + 2)
            u.GetWindowTextW(h, b, n + 2)
            rows.append((h, b.value))
        return True

    u.EnumWindows(cb, 0)
    return rows


def main():
    t = make_taskbar()
    args = [a for a in sys.argv[1:] if a.isdigit()]
    if args:
        hwnds = [(int(a), "") for a in args]
    else:
        keys = ("微乐家乡麻将", "麻将AI控制面板", "微乐")
        hwnds = [(h, ttl) for h, ttl in enum_titled() if any(k in ttl for k in keys)]

    if not hwnds:
        print("[X] 没找到窗口，先跑 taskbar_fix.py --list")
        return

    for h, ttl in hwnds:
        if not u.IsWindow(h):
            print("[X] hwnd=%s 已失效" % h)
            continue
        try:
            t["DeleteTab"](t["_ptr"], h)     # 先删，清掉旧的坏记录
        except Exception:
            pass
        t["AddTab"](t["_ptr"], h)            # 再插，强制生成按钮
        print("[OK] AddTab hwnd=%-9d %s" % (h, ttl))

    try:
        t["ActivateTab"](t["_ptr"], hwnds[-1][0])
    except Exception:
        pass
    print("\n任务栏按钮已插入。若图标仍显示为 Python 通用图标，那是图标来源问题，不影响点击。")


if __name__ == "__main__":
    main()
# -*- coding: utf-8 -*-
"""
set_exe_icon.py — 给 exe 文件替换/写入图标资源（PE 资源段操作）

原理：
    Windows 的 exe 图标存在 PE 的 .rsrc 段里，类型 RT_GROUP_ICON(14) + RT_ICON(3)。
    UpdateResource / BeginUpdateResource 这组 API 可以原地改写资源，
    不需要重打包，也不需要任何签名。

用法：
    python set_exe_icon.py 麻将面板.exe mahjong.ico
"""
import ctypes
import ctypes.wintypes as wt
import os
import struct
import sys

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

RT_ICON = 3
RT_GROUP_ICON = 14
LANG_NEUTRAL = 0


def parse_ico(path):
    """解析 ICO，返回 [(size, bytes_of_dib), ...] 和 group 需要的条目"""
    data = open(path, "rb").read()
    reserved, typ, count = struct.unpack("<HHH", data[:6])
    if reserved != 0 or typ != 1:
        raise ValueError("不是 ICO 文件")

    entries = []
    off = 6
    for i in range(count):
        w, h, ncol, res, planes, bpp, size, offset = struct.unpack("<BBBBHHII", data[off:off + 16])
        off += 16
        w = w or 256
        h = h or 256
        entries.append({
            "w": w, "h": h, "ncol": ncol, "res": res,
            "planes": planes, "bpp": bpp,
            "data": data[offset:offset + size],
        })
    return entries


def build_group(entries):
    """
    RT_GROUP_ICON 的结构：
        GRPICONDIR  6 字节
        然后每个条目 14 字节（GRPICONDIRENTRY）
    注意：这里用 nID 而不是 dwOffset，指向 RT_ICON 的 ID。
    """
    buf = struct.pack("<HHH", 0, 1, len(entries))
    for i, e in enumerate(entries, start=1):
        buf += struct.pack("<BBBBHHIH",
                           e["w"] if e["w"] < 256 else 0,
                           e["h"] if e["h"] < 256 else 0,
                           e["ncol"], e["res"], e["planes"], e["bpp"],
                           len(e["data"]), i)
    return buf


def set_icon(exe_path, ico_path):
    entries = parse_ico(ico_path)
    group = build_group(entries)

    exe_path = os.path.abspath(exe_path)
    # 备份
    bak = exe_path + ".bak"
    if not os.path.exists(bak):
        with open(exe_path, "rb") as f:
            open(bak, "wb").write(f.read())

    kernel32.BeginUpdateResourceW.argtypes = [wt.LPCWSTR, wt.BOOL]
    kernel32.BeginUpdateResourceW.restype = wt.HANDLE
    kernel32.UpdateResourceW.argtypes = [wt.HANDLE, wt.LPVOID, wt.LPVOID,
                                         wt.WORD, wt.LPVOID, wt.DWORD]
    kernel32.UpdateResourceW.restype = wt.BOOL
    kernel32.EndUpdateResourceW.argtypes = [wt.HANDLE, wt.BOOL]
    kernel32.EndUpdateResourceW.restype = wt.BOOL

    h = kernel32.BeginUpdateResourceW(exe_path, False)
    if not h:
        raise OSError("BeginUpdateResource 失败: %d" % ctypes.get_last_error())

    ok = True
    # 逐个写 RT_ICON，ID 从 1 开始
    for i, e in enumerate(entries, start=1):
        buf = ctypes.create_string_buffer(e["data"], len(e["data"]))
        if not kernel32.UpdateResourceW(h, ctypes.c_void_p(RT_ICON),
                                        ctypes.c_void_p(i), LANG_NEUTRAL,
                                        buf, len(e["data"])):
            print("  RT_ICON %d 写入失败 err=%d" % (i, ctypes.get_last_error()))
            ok = False

    # 写 RT_GROUP_ICON，ID 必须和 exe 原来的一致（一般是 1）
    gbuf = ctypes.create_string_buffer(group, len(group))
    if not kernel32.UpdateResourceW(h, ctypes.c_void_p(RT_GROUP_ICON),
                                    ctypes.c_void_p(1), LANG_NEUTRAL,
                                    gbuf, len(group)):
        print("  RT_GROUP_ICON 写入失败 err=%d" % ctypes.get_last_error())
        ok = False

    if not kernel32.EndUpdateResourceW(h, not ok):
        raise OSError("EndUpdateResource 失败: %d" % ctypes.get_last_error())
    return ok


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    exe, ico = sys.argv[1], sys.argv[2]
    print("写入图标 %s -> %s" % (ico, exe))
    ok = set_icon(exe, ico)
    print("完成" if ok else "部分失败")
    size = os.path.getsize(exe)
    print("exe 现在 %d 字节" % size)
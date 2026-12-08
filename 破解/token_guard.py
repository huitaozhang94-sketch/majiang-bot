# -*- coding: utf-8 -*-
"""
token_guard.py — 只在 token 文件缺失时重建（不覆盖已有内容）

为什么之前那版有问题：
    旧版每 0.5 秒无条件重写 LOCAL-TESTTOKEN，会覆盖掉程序写入的真实令牌。
    本版只在「文件不存在或为空」时才重建，绝不覆盖程序自己写的令牌。

令牌值优先用设备指纹派生（换设备/换网卡仍能自动生成），
配合本地 8100 的 /license/refresh 永不弹卡密。

用法：
    python token_guard.py            常驻守护（推荐，w 隐藏窗口用 pythonw）
    python token_guard.py --once     只检查一次
    python token_guard.py --stop     结束所有守护进程
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import socket
import sys
import time

ALL_BOTS = [
    r"D:\EDY_桌面\MAJIANG\破解\runtime\normal-login",
    r"D:\EDY_桌面\MAJIANG\解包\WeileMahjongBot",
]

INTERVAL = 1.0
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_guard.log")


def log(msg):
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def derive_token():
    """用设备指纹派生稳定令牌；拿不到指纹就退化为机器名哈希。"""
    try:
        import importlib.util
        for bot in ALL_BOTS:
            p = os.path.join(bot, "_internal", "mahjong_license.py")
            if not os.path.isfile(p):
                continue
            spec = importlib.util.spec_from_file_location("_ml_probe", p)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fp = mod.get_device_id()
            if fp:
                return ("LOCAL-" + fp[:48] + "\r\n").encode()
    except Exception:
        pass
    seed = (socket.gethostname() + os.environ.get("USERNAME", "")).encode()
    return ("LOCAL-" + hashlib.sha256(seed).hexdigest()[:48] + "\r\n").encode()


def heal(bot):
    """返回 True 表示做了修复。"""
    data = os.path.join(bot, "data")
    tok = os.path.join(data, ".device_token")
    bak = os.path.join(data, ".device_token.bak")
    try:
        os.makedirs(data, exist_ok=True)
        if os.path.isfile(tok) and os.path.getsize(tok) > 0:
            return False                      # 已存在且非空 -> 不碰
        if os.path.isfile(bak) and os.path.getsize(bak) > 0:
            with open(bak, "rb") as f:
                val = f.read()
            src = "备份"
        else:
            val = derive_token()
            src = "设备指纹"
        with open(tok, "wb") as f:
            f.write(val)
        log("[+] 重建 %s  (%s, %d bytes)" % (tok, src, len(val)))
        return True
    except Exception as e:
        log("[!] %s 失败: %s" % (bot, e))
        return False


def pid_of_guards():
    """枚举其它 token_guard 进程"""
    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll
    psapi = ctypes.windll.psapi
    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_VM_READ = 0x0010
    PROCESS_TERMINATE = 0x0001

    class UNICODE_STRING(ctypes.Structure):
        _fields_ = [("Length", wt.USHORT), ("MaximumLength", wt.USHORT),
                    ("Buffer", ctypes.c_void_p)]

    class PBI(ctypes.Structure):
        _fields_ = [("Reserved1", ctypes.c_void_p),
                    ("PebBaseAddress", ctypes.c_void_p),
                    ("Reserved2", ctypes.c_void_p * 2),
                    ("UniqueProcessId", ctypes.c_void_p),
                    ("Reserved3", ctypes.c_void_p)]

    def read(h, addr, size):
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t(0)
        if not kernel32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, size,
                                          ctypes.byref(got)):
            return None
        return buf.raw[:got.value]

    def cmdline(pid):
        h = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
        if not h:
            return None
        try:
            pbi = PBI()
            if ntdll.NtQueryInformationProcess(h, 0, ctypes.byref(pbi),
                                               ctypes.sizeof(pbi), None) != 0:
                return None
            p = read(h, pbi.PebBaseAddress + 0x20, 8)
            if not p:
                return None
            params = int.from_bytes(p, 'little')
            us = read(h, params + 0x70, 16)
            if not us:
                return None
            maxl = ctypes.c_ushort.from_buffer_copy(us[2:4]).value
            bp = int.from_bytes(us[8:16], 'little')
            raw = read(h, bp, maxl)
            return raw.decode('utf-16-le', 'replace') if raw else None
        finally:
            kernel32.CloseHandle(h)

    arr = (ctypes.c_ulong * 8192)()
    need = ctypes.c_ulong(0)
    psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(need))
    n = need.value // ctypes.sizeof(ctypes.c_ulong)
    me = kernel32.GetCurrentProcessId()
    out = []
    for i in range(n):
        pid = arr[i]
        if not pid or pid == me:
            continue
        cl = cmdline(pid)
        if cl and 'token_guard' in cl:
            out.append(pid)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--stop", action="store_true")
    a = ap.parse_args()

    if a.stop:
        pids = pid_of_guards()
        k = ctypes.windll.kernel32
        for pid in pids:
            h = k.OpenProcess(0x0001, False, pid)
            if h:
                k.TerminateProcess(h, 0)
                k.CloseHandle(h)
                log("已结束 pid=%d" % pid)
        if not pids:
            log("没有运行中的守护")
        return

    if a.once:
        for bot in ALL_BOTS:
            if os.path.isdir(bot):
                heal(bot)
        return

    log("[*] 守护启动，间隔 %.1fs。只在文件缺失时重建，绝不覆盖已有令牌。" % INTERVAL)
    n = 0
    try:
        while True:
            for bot in ALL_BOTS:
                if os.path.isdir(bot):
                    if heal(bot):
                        n += 1
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        log("[*] 退出，共修复 %d 次" % n)


if __name__ == "__main__":
    main()
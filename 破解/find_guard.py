# -*- coding: utf-8 -*-
"""读进程命令行（走 NtQueryInformationProcess + PEB），找出 token_guard 并终止"""
import ctypes
import ctypes.wintypes as wt
import sys

kernel32 = ctypes.windll.kernel32
ntdll = ctypes.windll.ntdll
psapi = ctypes.windll.psapi

PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
PROCESS_TERMINATE = 0x0001


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [("Length", wt.USHORT),
                ("MaximumLength", wt.USHORT),
                ("Buffer", ctypes.c_void_p)]


class PROCESS_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [("Reserved1", ctypes.c_void_p),
                ("PebBaseAddress", ctypes.c_void_p),
                ("Reserved2", ctypes.c_void_p * 2),
                ("UniqueProcessId", ctypes.c_void_p),
                ("Reserved3", ctypes.c_void_p)]


def _pids():
    arr = (ctypes.c_ulong * 8192)()
    need = ctypes.c_ulong(0)
    psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(need))
    n = need.value // ctypes.sizeof(ctypes.c_ulong)
    return [arr[i] for i in range(n) if arr[i]]


def _read(h, addr, size):
    buf = ctypes.create_string_buffer(size)
    got = ctypes.c_size_t(0)
    if not kernel32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, size, ctypes.byref(got)):
        return None
    return buf.raw[:got.value]


def cmdline(pid):
    h = kernel32.OpenProcess(
        PROCESS_QUERY_INFORMATION | PROCESS_VM_READ | PROCESS_TERMINATE, False, pid)
    if not h:
        return None, None
    try:
        pbi = PROCESS_BASIC_INFORMATION()
        ret = ntdll.NtQueryInformationProcess(
            h, 0, ctypes.byref(pbi), ctypes.sizeof(pbi), None)
        if ret != 0 or not pbi.PebBaseAddress:
            return None, h
        # PEB->ProcessParameters 在 64 位下偏移 0x20
        p = _read(h, pbi.PebBaseAddress + 0x20, 8)
        if not p:
            return None, h
        params = int.from_bytes(p, 'little')
        # ProcessParameters->CommandLine 偏移 0x70
        us = _read(h, params + 0x70, ctypes.sizeof(UNICODE_STRING))
        if not us:
            return None, h
        length, maxlen, bufptr = ctypes.c_ushort.from_buffer_copy(us[:2]).value, None, None
        maxl = ctypes.c_ushort.from_buffer_copy(us[2:4]).value
        bp = int.from_bytes(us[8:16], 'little')
        raw = _read(h, bp, maxl or length)
        if not raw:
            return None, h
        return raw.decode('utf-16-le', 'replace'), h
    finally:
        pass


def main():
    kill = '--kill' in sys.argv
    me = kernel32.GetCurrentProcessId()
    hits = []
    for pid in _pids():
        if pid == me:
            continue
        cl, h = cmdline(pid)
        if h:
            kernel32.CloseHandle(h)
        if not cl:
            continue
        if 'token_guard' in cl:
            hits.append((pid, cl))
    for pid, cl in hits:
        print("FOUND pid=%d  %s" % (pid, cl))
    if kill and hits:
        for pid, cl in hits:
            h = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
            if h:
                kernel32.TerminateProcess(h, 0)
                kernel32.CloseHandle(h)
                print("  -> killed %d" % pid)
    if not hits:
        print("未找到 token_guard 进程")


if __name__ == '__main__':
    main()
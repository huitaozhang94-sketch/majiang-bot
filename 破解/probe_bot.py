# -*- coding: utf-8 -*-
"""启动指定目录的机器人，跟踪进程存活与窗口标题，抓 stdout/stderr。"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time

ARGS = ["--mode", "window", "--ai-mode", "solo",
        "--no-session-grab", "--no-collect-mismatch", "--no-save-capture"]


def windows_of(pid):
    u = ctypes.windll.user32
    out = []

    def cb(h, l):
        if not u.IsWindowVisible(h):
            return True
        n = u.GetWindowTextLengthW(h)
        if n == 0:
            return True
        b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, b, n + 1)
        p2 = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p2))
        if p2.value == pid and b.value.strip():
            r = wt.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            out.append("%r %dx%d" % (b.value, r.right - r.left, r.bottom - r.top))
        return True

    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
    return out


def run(path, seconds=20, label=""):
    print("=" * 60)
    print("[%s] %s" % (label, path))
    tok = os.path.join(path, "data", ".device_token")
    print("  token 存在:", os.path.exists(tok),
          "  内容:", open(tok, 'rb').read() if os.path.exists(tok) else b'')

    p = subprocess.Popen(
        [os.path.join(path, "WeileMahjongBot.exe")] + ARGS,
        cwd=path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=dict(os.environ, PYTHONUNBUFFERED="1"))

    for i in range(seconds // 4):
        time.sleep(4)
        if p.poll() is not None:
            print("  [%2ds] EXITED code=%s" % ((i + 1) * 4, p.returncode))
            out = p.stdout.read().decode("utf-8", "replace")
            print("  --- stdout/stderr 尾部 ---")
            print("\n".join("   " + x for x in out.strip().split("\n")[-15:]))
            break
        print("  [%2ds] alive  windows=%s" % ((i + 1) * 4, windows_of(p.pid) or "none"))
    else:
        print("  [OK] 20s 仍存活，窗口:", windows_of(p.pid) or "none")

    try:
        log = os.path.join(path, "logs", "weile-bot.log")
        if os.path.exists(log):
            tail = open(log, encoding="utf-8", errors="replace").read().strip().split("\n")[-6:]
            print("  --- weile-bot.log 尾部 ---")
            for x in tail:
                print("   " + x[:150])
    except Exception as e:
        print("  日志读失败:", e)

    p.kill()
    time.sleep(3)


if __name__ == "__main__":
    target = sys.argv[1]
    lab = sys.argv[2] if len(sys.argv) > 2 else ""
    run(target, int(sys.argv[3]) if len(sys.argv) > 3 else 20, lab)
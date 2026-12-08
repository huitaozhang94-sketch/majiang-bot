# -*- coding: utf-8 -*-
"""麻将自动打牌服务守护进程。

由 Windows 启动文件夹的 bat 在登录时拉起，完全脱离 WorkBuddy/对话会话，
因此不会随对话轮次或 WorkBuddy 退出而被清理。

职责：
- 常驻循环，每 3 秒检测 8102（策略服务）与 8100（桥接服务）健康。
- 哪个掉了就用 pythonw 重新拉起哪个（CREATE_NO_WINDOW，无黑框）。
- 8102 策略服务进程本身已在 wrapper 内自带 8100 桥接线程；
  这里仍独立守护 8100，双保险。

日志文件：watchdog_services.log
"""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHONW = Path(r"C:\Users\EDY\AppData\Local\Programs\Python\Python312\pythonw.exe")
if not PYTHONW.exists():
    PYTHONW = Path(sys.executable).with_name("pythonw.exe")

STRATEGY = HERE / "live_advice" / "strategy_endpoint.py"
BRIDGE = HERE / "bridge_8100.py"
LOG = HERE / "watchdog_services.log"
INTERVAL = 3
CREATE_NO_WINDOW = 0x08000000
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_LOCK = None


def log(msg):
    try:
        with LOG.open("a", encoding="utf-8") as f:
            f.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + str(msg) + "\n")
    except Exception:
        pass


def healthy(port, path="/health"):
    try:
        with opener.open("http://127.0.0.1:%d%s" % (port, path), timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def spawn(script, *args):
    try:
        subprocess.Popen(
            [str(PYTHONW), "-u", str(script), *args],
            cwd=str(HERE), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW, close_fds=True)
        log("spawned %s %s" % (script.name, " ".join(args)))
    except Exception as exc:
        log("spawn failed %s: %r" % (script.name, exc))


def acquire_single_instance():
    """Windows 文件独占锁：已有守护实例在跑则返回 False。"""
    import msvcrt
    lock_path = HERE / "watchdog_services.lock"
    f = lock_path.open("a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        f.seek(0)
        f.truncate()
        f.write(str(os.getpid()))
        f.flush()
        return f  # 保持句柄，防止被 GC 释放锁
    except OSError:
        f.close()
        return None


def main():
    global _LOCK
    _LOCK = acquire_single_instance()
    if _LOCK is None:
        log("another watchdog instance already running, exit")
        return
    log("=== watchdog start pid=%d ===" % os.getpid())
    while True:
        try:
            if not healthy(8102):
                log("8102 down -> restart strategy")
                spawn(STRATEGY, "--port", "8102")
                time.sleep(4)
            if not healthy(8100):
                log("8100 down -> restart bridge")
                spawn(BRIDGE, "--port", "8100", "--strategy", "http://127.0.0.1:8102")
                time.sleep(4)
        except Exception as exc:
            log("loop error: %r" % exc)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()

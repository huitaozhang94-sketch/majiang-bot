#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
panel.py — 独立控制面板（不依赖原程序的 tkinter 打包）

为什么要有它:
    原版 WeileMahjongBot.exe 的 ControlPanel 依赖 PyInstaller 打包的 tk 运行时，
    在某些机器/会话下窗口起不来（进程活着但无窗口）。本面板用系统 Python 的
    tkinter，直连本地服务 + 读日志，功能对齐原版关键信息。

用法:
    python panel.py
  或双击 打开面板.bat

显示内容:
    左：状态灯（license 服务 / 解码器 hook / 机器人进程 / game 帧）
    右上：实时日志（tail logs/weile-bot.log）
    右下：决策记录（/decide_state 的请求与响应，来自服务端 stdout 重定向）
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import ttk
import launch_robot

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # D:\EDY_桌面\MAJIANG
BOT = os.path.join(ROOT, "解包", "WeileMahjongBot")
SRV = os.path.join(HERE, "srv", "license_server.py")
LOG = os.path.join(BOT, "logs", "weile-bot.log")
SRV_LOG = os.path.join(HERE, "srv_out.txt")
PORT = 8100

PY312 = None
for c in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312\python.exe"),
          r"C:\Python312\python.exe"):
    if os.path.exists(c):
        PY312 = c
        break
PY = PY312 or sys.executable

BG, FG, FRAME = "#1e1e1e", "#e8e8e8", "#2d2d2d"
GREEN, RED, GRAY, ACCENT = "#4ec9b0", "#f48771", "#808080", "#007acc"


# ---------------- 状态探测 ----------------

def http_ok(path="/health", timeout=1.5):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (PORT, path), timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def proc_pids(name):
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s" % name, "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, encoding="gbk", errors="replace",
                             creationflags=launch_robot.NO_WINDOW).stdout
    except Exception:
        return []
    pids = []
    for line in out.strip().splitlines():
        parts = line.split('","')
        if len(parts) > 1:
            try:
                pids.append(int(parts[1].strip('"')))
            except ValueError:
                pass
    return pids


def flue_pids():
    """返回已加载 flue.dll 的 WeChatAppEx PID 列表"""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-Process WeChatAppEx -ErrorAction SilentlyContinue | "
             "ForEach-Object { $p=$_; "
             "if($p.Modules | Where-Object {$_.ModuleName -like 'flue*'}){ $p.Id } }"],
            capture_output=True, text=True, timeout=8,
            creationflags=launch_robot.NO_WINDOW).stdout
        return [int(x) for x in out.split() if x.strip().isdigit()]
    except Exception:
        return []


def tail(path, n=40):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 120000))
            data = f.read().decode("utf-8", errors="replace")
        lines = [l for l in data.split("\n") if l.strip()]
        return lines[-n:]
    except Exception:
        return []


# ---------------- 面板 ----------------

class Panel(object):
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("微乐麻将 - 本地控制面板")
        self.root.configure(bg=BG)
        self.root.geometry("1120x720")
        self.root.minsize(900, 560)
        self._srv_proc = None
        self._bot_proc = None
        self._build()
        self._tick()

    # ---- UI ----
    def _build(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=FG, font=("Microsoft YaHei UI", 9))
        style.configure("H.TLabel", background=BG, foreground=ACCENT,
                        font=("Microsoft YaHei UI", 11, "bold"))

        # 顶栏
        top = tk.Frame(self.root, bg=FRAME, height=48)
        top.pack(fill="x", side="top")
        tk.Label(top, text="  微乐麻将 · 本地破解版", bg=FRAME, fg=FG,
                 font=("Microsoft YaHei UI", 12, "bold")).pack(side="left", pady=10)

        self.btn_srv = tk.Button(top, text="启动服务", command=self.start_srv,
                                 bg=ACCENT, fg="white", relief="flat", width=10)
        self.btn_srv.pack(side="right", padx=4, pady=8)
        self.btn_bot = tk.Button(top, text="启动机器人", command=self.start_bot,
                                 bg="#2d7d46", fg="white", relief="flat", width=12)
        self.btn_bot.pack(side="right", padx=4, pady=8)
        self.btn_stop = tk.Button(top, text="全部停止", command=self.stop_all,
                                  bg="#8b3a3a", fg="white", relief="flat", width=10)
        self.btn_stop.pack(side="right", padx=4, pady=8)

        # 状态区
        sf = tk.Frame(self.root, bg=BG)
        sf.pack(fill="x", padx=10, pady=(8, 4))
        self.lamps = {}
        for key, label in (("srv", "License 服务 8100"),
                           ("bot", "机器人进程"),
                           ("flue", "flue.dll hook"),
                           ("pkt", "牌局数据流")):
            row = tk.Frame(sf, bg=BG)
            row.pack(side="left", padx=(0, 22))
            dot = tk.Canvas(row, width=12, height=12, bg=BG, highlightthickness=0)
            dot.create_oval(2, 2, 11, 11, fill=GRAY, outline="", tags="d")
            dot.pack(side="left")
            tk.Label(row, text=label, bg=BG, fg=FG,
                     font=("Microsoft YaHei UI", 9)).pack(side="left", padx=5)
            self.lamps[key] = dot

        # 主体
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=10, pady=6)

        lf = tk.Frame(body, bg=FRAME)
        lf.pack(side="left", fill="both", expand=True)
        tk.Label(lf, text="决策记录", bg=FRAME, fg=ACCENT,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", padx=8, pady=(6, 2))
        self.txt_dec = tk.Text(lf, bg="#161616", fg=FG, insertbackground=FG,
                               font=("Consolas", 9), relief="flat", wrap="none")
        self.txt_dec.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        rf = tk.Frame(body, bg=FRAME)
        rf.pack(side="right", fill="both", expand=True, padx=(8, 0))
        tk.Label(rf, text="运行日志", bg=FRAME, fg=ACCENT,
                 font=("Microsoft YaHei UI", 10, "bold")).pack(anchor="w", padx=8, pady=(6, 2))
        self.txt_log = tk.Text(rf, bg="#161616", fg="#c8c8c8", insertbackground=FG,
                               font=("Consolas", 8), relief="flat", wrap="none")
        self.txt_log.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        self.status = tk.Label(self.root, text="就绪", bg=FRAME, fg=GRAY, anchor="w",
                               font=("Microsoft YaHei UI", 9))
        self.status.pack(fill="x", side="bottom")

        self._seen_log = 0
        self._seen_dec = 0

    # ---- 动作 ----
    def start_srv(self):
        if http_ok():
            self.status.config(text="服务已在运行")
            return
        try:
            self._srv_proc = launch_robot.WindowsDesktop().start_service()
            self.status.config(text="服务启动中...")
        except Exception as error:
            self.status.config(text="服务启动失败: %s" % error)

    def start_bot(self):
        try:
            self._bot_proc = subprocess.Popen(
                [PY, os.path.join(HERE, "launch_robot.py")], cwd=HERE,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=launch_robot.NO_WINDOW)
            self.status.config(text="正在打开原生控制面板...")
        except Exception as error:
            self.status.config(text="机器人启动失败: %s" % error)

    def stop_all(self):
        try:
            with launch_robot.InstanceLock(timeout_ms=0):
                desktop = launch_robot.WindowsDesktop()
                for process in launch_robot.target_processes(desktop):
                    desktop.terminate_bot(process.pid)
            if self._srv_proc:
                self._srv_proc.terminate()
            self.status.config(text="已停止机器人及本面板启动的服务")
        except Exception as error:
            self.status.config(text="停止失败: %s" % error)

    # ---- 定时刷新 ----
    def _dot(self, key, ok, tip=""):
        c = self.lamps[key]
        c.itemconfig("d", fill=GREEN if ok else RED)

    def _tick(self):
        try:
            srv = http_ok()
            bots = [process.pid for process in launch_robot.target_processes(launch_robot.WindowsDesktop())]
            flues = flue_pids()
            self._dot("srv", srv)
            self._dot("bot", bool(bots))
            self._dot("flue", bool(flues))

            # 日志
            lines = tail(LOG, 60)
            pkt = any(("包#" in l) or ("wmsg=" in l) for l in lines[-25:])
            self._dot("pkt", pkt)

            if lines:
                txt = "\n".join(l[11:23] + " " + l[24:] if len(l) > 24 else l for l in lines)
                if txt != self.txt_log.get("1.0", "end-1c"):
                    self.txt_log.delete("1.0", "end")
                    self.txt_log.insert("end", txt)
                    self.txt_log.see("end")

            # 决策记录（从服务 stdout 抓 << /decide_state 与 >> action）
            sl = tail(SRV_LOG, 200) if os.path.exists(SRV_LOG) else []
            dec = [l for l in sl if l.strip().startswith(("<<", ">>", "[*]"))]
            if dec:
                txt = "\n".join(dec[-40:])
                if txt != self.txt_dec.get("1.0", "end-1c"):
                    self.txt_dec.delete("1.0", "end")
                    self.txt_dec.insert("end", txt)
                    self.txt_dec.see("end")

            self.status.config(
                text="服务:%s  机器人:%s  flue进程:%s  牌局帧:%s" % (
                    "OK" if srv else "--",
                    ",".join(map(str, bots)) or "--",
                    ",".join(map(str, flues)) or "--",
                    "有" if pkt else "无"))
        except Exception as e:
            self.status.config(text="刷新异常: %r" % (e,))
        self.root.after(1500, self._tick)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Panel().run()

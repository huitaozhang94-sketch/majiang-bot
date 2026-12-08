#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""8100 全端点桥接服务。

背景：原生机器人 WeileMahjongBot.exe 命令行写死连 http://127.0.0.1:8100，
需要 /hook-offsets（hook 偏移表）、/decide_state（出牌决策）、license 端点。
启动器 v2 只拉起 8102 的冻结策略包，8100 无人监听，导致机器人连不上、弹窗 pass。

本服务绑定 8100：
  - /hook-offsets /version/latest /health  -> 本地应答
  - /license/*  /heartbeat                 -> 本地应答（避免卡密弹窗）
  - /decide_state /decide                  -> 代理到 8102 的冻结策略服务
  - /report_state                          -> 立即回 ok
"""
import argparse
import json
import os
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import urllib.request

HERE = Path(__file__).resolve().parent
SRV_DIR = HERE / "srv"
OFFSETS_FILE = SRV_DIR / "hook_offsets.json"
STRATEGY_URL = "http://127.0.0.1:8102"
MAX_DAYS = 3650
TOKEN_PREFIX = "LOCAL-"

issued = {}
TRACE_LOCK = threading.Lock()
# 绕过系统代理：本机地址绝不能走 v2rayN/Mihomo 之类的上游代理
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

DEFAULT_HOOK_OFFSETS = {
    "20005": "0x3a8c500",
    "20079": "0x3a95a80",
    "20089": "0x3a96060",
    "25715": {"offset": "0x5766ae0", "abi": "framev1", "hdr_check": "sess0"},
    "26073": {"offset": "0x58338B0", "abi": "framev1", "hdr_check": "sess0"},
    "26502": {"offset": "0x5ca28e0", "abi": "framev1", "hdr_check": "sess0"},
    "26503": {"offset": "0x5d58d50", "abi": "framev1", "hdr_check": "sess0"},
}


def load_hook_offsets():
    try:
        raw = json.loads(OFFSETS_FILE.read_text(encoding="utf-8"))
        out = {k: v for k, v in raw.items() if not k.startswith("_")}
        if not out:
            return dict(DEFAULT_HOOK_OFFSETS), "内置(空文件)"
        return out, "文件"
    except FileNotFoundError:
        return dict(DEFAULT_HOOK_OFFSETS), "内置(无文件)"
    except Exception as exc:
        print("[!] hook_offsets.json 解析失败: %r，回落到内置表" % (exc,), flush=True)
        return dict(DEFAULT_HOOK_OFFSETS), "内置(解析失败)"


HOOK_OFFSETS, OFFSETS_SRC = load_hook_offsets()


def make_token(fp):
    return "%s%s-%d" % (TOKEN_PREFIX, (fp or "nofp")[:16], int(time.time()))


def forward(path, body, timeout=30):
    """把决策请求转发到 8102 冻结策略包，原样返回其响应。"""
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        STRATEGY_URL + path, data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    with OPENER.open(req, timeout=timeout) as response:
        return json.loads(response.read(262144).decode("utf-8"))


class Handler(BaseHTTPRequestHandler):
    server_version = "MahjongBridge/1.0"
    protocol_version = "HTTP/1.1"

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 <= n <= 8 * 1024 * 1024:
            raise ValueError("invalid request size")
        raw = self.rfile.read(n) if n else b""
        body = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(body, dict):
            raise ValueError("request must be a JSON object")
        return body

    def _send(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def log_message(self, fmt, *args):
        print("  [%s] %s" % (self.address_string(), fmt % args), flush=True)

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/health", "/"):
            self._send({"ok": 1, "status": "healthy", "service": "mahjong-bridge",
                        "strategy": STRATEGY_URL, "ts": int(time.time())})
        elif p in ("/hook-offsets", "/hook_offsets"):
            self._send(HOOK_OFFSETS)
        elif p == "/version/latest":
            self._send({"version": "9.9.9", "download_url": "", "sha256": "", "status": "current"})
        else:
            self._send({"ok": 0, "error": "not found"}, 404)

    def do_POST(self):
        p = urlparse(self.path).path
        try:
            body = self._body()
        except (ValueError, UnicodeError) as exc:
            self.close_connection = True
            self._send({"ok": 0, "error": str(exc)}, 400)
            return

        if p in ("/decide_state", "/decide"):
            started = time.perf_counter()
            try:
                resp = forward(p, body)
                resp.setdefault("decision_id", uuid.uuid4().hex)
                ms = round((time.perf_counter() - started) * 1000, 1)
                print("  >> %s %s (%sms)" % (resp.get("action_type"),
                      resp.get("tile_label", ""), ms), flush=True)
                self._send(resp)
            except Exception as exc:
                print("[!] 代理到 %s 失败: %r" % (STRATEGY_URL, exc), flush=True)
                self._send({"action_type": "wait", "error": "strategy unreachable: %r" % (exc,)})
            return

        if p == "/report_state":
            self._send({"ok": 1})
            return

        if p in ("/license/redeem", "/license/applyLicense",
                 "/distribution/mahjong/applyLicense"):
            body.setdefault("card_no", body.get("card") or body.get("token") or "LOCAL")
            card = (body.get("card_no") or "").strip()
            fp = (body.get("fingerprint") or "").strip()
            if not card:
                self._send({"ok": 0, "error": "卡密为空"})
                return
            tok = make_token(fp)
            exp = int(time.time()) + MAX_DAYS * 86400
            issued[tok] = {"fp": fp, "exp": exp, "card": card}
            self._send({"ok": 1, "token": tok, "days_remaining": MAX_DAYS,
                        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp))})
            return

        if p in ("/license/refresh", "/license/verifyDevice",
                 "/distribution/mahjong/verifyDevice"):
            tok = (body.get("token") or "").strip()
            if not tok:
                tok = make_token((body.get("fingerprint") or body.get("device_id") or "LOCAL").strip())
            if tok not in issued:
                issued[tok] = {"fp": body.get("fingerprint", ""),
                               "exp": int(time.time()) + MAX_DAYS * 86400, "card": "local"}
            self._send({"ok": 1, "valid": True, "token": tok, "days_remaining": MAX_DAYS,
                        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                    time.gmtime(issued[tok]["exp"])),
                        "error": ""})
            return

        if p == "/license/status":
            tok = (body.get("token") or "").strip()
            exp = issued.get(tok, {}).get("exp") or (int(time.time()) + MAX_DAYS * 86400)
            self._send({"valid": True, "token": tok,
                        "device_id": issued.get(tok, {}).get("fp", ""),
                        "days_remaining": MAX_DAYS,
                        "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp)),
                        "cached_at": int(time.time()), "error": ""})
            return

        if p in ("/heartbeat", "/admin/heartbeat"):
            self._send({"ok": 1, "server_time": int(time.time()), "commands": [],
                        "auto_play": None, "notice": ""})
            return

        if p == "/admin/reload-offsets":
            global HOOK_OFFSETS, OFFSETS_SRC
            HOOK_OFFSETS, OFFSETS_SRC = load_hook_offsets()
            self._send({"ok": 1, "count": len(HOOK_OFFSETS), "source": OFFSETS_SRC})
            return

        self._send({"ok": 0, "error": "not found"}, 404)


def main():
    global STRATEGY_URL
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--strategy", default=STRATEGY_URL)
    a = ap.parse_args()
    STRATEGY_URL = a.strategy.rstrip("/")
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print("[*] bridge on http://%s:%d -> %s" % (a.host, a.port, STRATEGY_URL), flush=True)
    print("    端点: /hook-offsets /license/* /heartbeat /decide_state /decide /report_state /health", flush=True)
    print("    偏移表: %d 个版本 (%s)" % (len(HOOK_OFFSETS), OFFSETS_SRC), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

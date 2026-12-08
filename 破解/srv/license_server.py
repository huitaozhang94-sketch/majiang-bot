#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
license_server.py — 本地 license 服务，模拟 decision_server 的 /license/* 三端点。

协议（从 main.pyc 反汇编还原）:
    POST /license/redeem   {"card_no","fingerprint","idem_key"}  -> {"ok":1,"token":"...","days_remaining":N}
    POST /license/refresh  {"token"}                             -> {"ok":1,"token":"..."}
    POST /license/status   {"token"}                             -> {"valid":true,"days_remaining":N,"expires_at":"..."}
    GET  /health                                                 -> {"ok":1}

绑定 0.0.0.0:8100（可改）。启动后客户端指向 http://<本机IP>:8100。

用法:
    python license_server.py [--port 8100]
"""
import argparse
import hashlib
import json
import os
import threading
import time
import uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

MAX_DAYS = 3650
TOKEN_PREFIX = "LOCAL-"

issued = {}   # token -> {"fp":..., "exp": ts, "card":...}

TRACE_DIR = str(Path(__file__).resolve().parent / "decide_log")
TRACE_LOCK = threading.Lock()


def _source_revision():
    root = Path(__file__).resolve().parent.parent
    digest = hashlib.sha256()
    for name in ("srv/license_server.py", "srv/decider.py", "srv/room_rules.py", "srv/fan_width.py", "srv/manual_strategy.py", "srv/manual_targets.py", "srv/manual_risk.py", "srv/wait_inventory.py", "srv/big_hand_strategy.py", "srv/tile_state.py", "srv/public_feasibility.py",
                 "srv/defense.py", "srv/infer.py", "srv/route.py", "srv/seven_pairs.py",
                 "srv/decision_value.py", "srv/strategy_value.py", "srv/advice_text.py", "srv/chance_analysis.py",
                 "srv/continuation_search.py", "srv/rl_runtime.py", "training/policy.py",
                 "training/registry.py", "training/risk_calibration.py", "training/fast_shanten.py", "training/opening_search.py", "engine/mj_engine.py", "engine/suit_shanten.py", "engine/draw_context.py"):
        digest.update(name.encode("utf-8"))
        digest.update((root / name).read_bytes())
    return digest.hexdigest()[:16]


REVISION = _source_revision()

# ---- 远程 hook 偏移表（原由 https://mj.3xyou.club/hook-offsets 下发，现本地化）----
# 键 = RadiumWMPF 版本号（从 WeChatAppEx 命令行 RadiumWMPF\<ver>\ 提取）
# 值 = 字符串 offset 或 {"offset","abi","hdr_check"}
# 实际内容从同目录 hook_offsets.json 读取，改文件后重启服务即可生效。
DEFAULT_HOOK_OFFSETS = {
    "20005": "0x3a8c500",
    "20079": "0x3a95a80",
    "20089": "0x3a96060",
    "25715": {"offset": "0x5766ae0", "abi": "framev1", "hdr_check": "sess0"},
    "26073": {"offset": "0x58338B0", "abi": "framev1", "hdr_check": "sess0"},
    "26502": {"offset": "0x5ca28e0", "abi": "framev1", "hdr_check": "sess0"},
    "26503": {"offset": "0x5d58d50", "abi": "framev1", "hdr_check": "sess0"},
}

OFFSETS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook_offsets.json")


def load_hook_offsets():
    """读 hook_offsets.json；缺失/损坏时回落到内置表"""
    try:
        with open(OFFSETS_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        out = {k: v for k, v in raw.items() if not k.startswith("_")}
        if not out:
            return dict(DEFAULT_HOOK_OFFSETS), "内置(空文件)"
        return out, "文件"
    except FileNotFoundError:
        return dict(DEFAULT_HOOK_OFFSETS), "内置(无文件)"
    except Exception as e:
        print("[!] hook_offsets.json 解析失败: %r，回落到内置表" % (e,), flush=True)
        return dict(DEFAULT_HOOK_OFFSETS), "内置(解析失败)"


HOOK_OFFSETS, OFFSETS_SRC = load_hook_offsets()


def make_token(fp: str) -> str:
    return "%s%s-%d" % (TOKEN_PREFIX, (fp or "nofp")[:16], int(time.time()))


class Handler(BaseHTTPRequestHandler):
    server_version = "DecisionServer/1.0"
    protocol_version = "HTTP/1.1"

    # ---------- 工具 ----------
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
            # A cancelled health probe is a normal disconnect, not a service failure.
            self.close_connection = True

    def log_message(self, fmt, *args):
        print("  [%s] %s" % (self.address_string(), fmt % args), flush=True)

    # ---------- 路由 ----------
    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/health", "/"):
            self._send({"ok": 1, "status": "healthy", "ts": int(time.time()),
                        "revision": REVISION})
        elif p in ("/hook-offsets", "/hook_offsets"):
            # 顶掉 https://mj.3xyou.club/hook-offsets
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
        print("  << %s %s" % (p, json.dumps(body, ensure_ascii=False)[:200]), flush=True)

        if p == "/license/redeem":
            self.handle_redeem(body)
        elif p in ("/license/refresh", "/license/verifyDevice",
                   "/distribution/mahjong/verifyDevice"):
            self.handle_refresh(body)
        elif p in ("/license/applyLicense", "/distribution/mahjong/applyLicense"):
            # 激活申请：等价于用任意卡密兑换，直接签发
            body.setdefault("card_no", body.get("card") or body.get("token") or "LOCAL")
            self.handle_redeem(body)
        elif p == "/license/status":
            self.handle_status(body)
        elif p == "/decide_state":
            self.handle_decide_state(body)
        elif p == "/decide":
            self.handle_decide(body)
        elif p == "/report_state":
            self._send({"ok": 1})
        elif p in ("/heartbeat", "/admin/heartbeat"):
            self.handle_heartbeat(body)
        elif p == "/admin/reload-offsets":
            self.handle_reload_offsets()
        else:
            self._send({"ok": 0, "error": "not found"}, 404)

    def handle_heartbeat(self, body):
        """remote_control 心跳：原服务端会下发命令，这里恒返回空命令表"""
        self._send({
            "ok": 1,
            "server_time": int(time.time()),
            "commands": [],
            "auto_play": None,
            "notice": "",
        })

    def handle_reload_offsets(self):
        """热重载 hook_offsets.json，无需重启进程"""
        global HOOK_OFFSETS, OFFSETS_SRC
        HOOK_OFFSETS, OFFSETS_SRC = load_hook_offsets()
        print("  [*] 偏移表已重载: %d 个版本 (%s)" % (len(HOOK_OFFSETS), OFFSETS_SRC), flush=True)
        self._send({"ok": 1, "count": len(HOOK_OFFSETS),
                    "source": OFFSETS_SRC, "offsets": HOOK_OFFSETS})

    # ---------- license ----------
    def handle_redeem(self, body):
        card = (body.get("card_no") or "").strip()
        fp = (body.get("fingerprint") or "").strip()
        if not card:
            self._send({"ok": 0, "error": "卡密为空"})
            return
        # 任意卡密都放行，只校验非空 + 长度下限（可按需加白名单）
        tok = make_token(fp)
        exp = int(time.time()) + MAX_DAYS * 86400
        issued[tok] = {"fp": fp, "exp": exp, "card": card}
        print("  [*] mint token for %s" % fp[:16], flush=True)
        self._send({"ok": 1, "token": tok, "days_remaining": MAX_DAYS,
                    "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp))})

    def handle_refresh(self, body):
        tok = (body.get("token") or "").strip()
        # 本地服务不做吊销，空 token 也直接签发，避免客户端走卡密弹窗
        if not tok:
            tok = make_token((body.get("fingerprint") or body.get("device_id") or "LOCAL").strip())
        if tok not in issued:
            issued[tok] = {"fp": body.get("fingerprint", ""),
                           "exp": int(time.time()) + MAX_DAYS * 86400,
                           "card": "local"}
        self._send({"ok": 1, "valid": True, "token": tok, "days_remaining": MAX_DAYS,
                    "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                time.gmtime(issued[tok]["exp"])),
                    "error": ""})

    def handle_status(self, body):
        tok = (body.get("token") or "").strip()
        exp = issued.get(tok, {}).get("exp") or (int(time.time()) + MAX_DAYS * 86400)
        self._send({
            "valid": True,
            "token": tok,
            "device_id": issued.get(tok, {}).get("fp", ""),
            "days_remaining": MAX_DAYS,
            "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(exp)),
            "cached_at": int(time.time()),
            "error": "",
        })

    # ---------- 决策（本地引擎） ----------
    def handle_decide_state(self, body):
        from decider import decide_state
        started = time.perf_counter()
        received_at = time.strftime("%Y-%m-%d %H:%M:%S")
        try:
            resp = decide_state(body)
        except Exception as e:
            import traceback
            traceback.print_exc()
            resp = {"action_type": "wait", "error": repr(e)}
        resp["decision_id"] = uuid.uuid4().hex
        record = {"ts": received_at, "body": body, "response": resp,
                  "revision": REVISION, "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                  "kind": "diagnostic" if body.get("diagnostic") is True else "game"}
        try:
            with TRACE_LOCK:
                os.makedirs(TRACE_DIR, exist_ok=True)
                filename = os.path.join(TRACE_DIR, "decide_%s.jsonl" % received_at[:10].replace("-", ""))
                with open(filename, "a", encoding="utf-8") as output:
                    output.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError as error:
            print("[!] decision log write failed: %r" % error, flush=True)
        print("  >> %s %s" % (resp.get("action_type"), resp.get("tile_label", "")), flush=True)
        self._send(resp)

    def handle_decide(self, body):
        # 截图通道缺少可用识别时等待；pass 在原生客户端会主动点击过。
        self._send({"action_type": "wait", "decider": "local-novision"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--host", default="0.0.0.0")
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print("[*] license+decide server on http://%s:%d" % (a.host, a.port), flush=True)
    print("    端点: /license/status /license/redeem /license/refresh", flush=True)
    print("          /decide_state /decide /report_state", flush=True)
    print("          /hook-offsets /version/latest /health", flush=True)
    print("    偏移表: %d 个版本 (%s)" % (len(HOOK_OFFSETS), OFFSETS_SRC), flush=True)
    print("    编辑偏移: %s  （改完重启本服务）" % OFFSETS_FILE, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] bye")


if __name__ == "__main__":
    main()

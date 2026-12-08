# -*- coding: utf-8 -*-
"""
lic_server.py — 本地授权 + 决策服务（替代 mj.3xyou.club）

实现的端点（协议来自 main.py 反编译）：
    POST /license/refresh   {"token": "..."}                -> {"ok": true, "token": "..."}
    POST /license/redeem    {"card_no","fingerprint","idem_key"} -> {"ok": true, "token": "..."}
    GET  /health                                            -> {"ok": true}
    POST /decide_state      {...}                           -> 决策响应（透传/本地规则）

用法：
    python lic_server.py              默认 0.0.0.0:8100
    python lic_server.py --port 8443 --tls

设计要点：
    - /license/refresh 永远返回 ok+token，所以「已存令牌」永远续期成功，永不弹卡密
    - /license/redeem 接受任意卡密，返回新 token
    - token 由 fingerprint 派生，换设备也能生成新令牌
"""
import argparse
import hashlib
import json
import os
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lic_server.log")
_LOG_LOCK = threading.Lock()


def log(msg):
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with _LOG_LOCK:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    except Exception:
        pass


def mint_token(fingerprint):
    """由设备指纹派生稳定 token（幂等：同设备永远同一 token）"""
    seed = ("mahjong-local-%s" % (fingerprint or "")).encode("utf-8")
    h = hashlib.sha256(seed).hexdigest()
    return "LOCAL-%s" % h[:48]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "LocalLic/1.0"

    def log_message(self, fmt, *args):
        log("  [http] " + (fmt % args))

    # ---------- 基础 ----------
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        raw = self.rfile.read(n) if n > 0 else b""
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            return {"_raw": raw.decode("utf-8", "replace")}

    # ---------- 路由 ----------
    def do_GET(self):
        p = urlparse(self.path).path.rstrip("/")
        if p in ("/health", ""):
            self._send(200, {"ok": True, "service": "local-lic",
                             "time": int(time.time())})
        elif p == "/hook-offsets":
            self._send(200, {"ok": True, "offsets": {}})
        else:
            self._send(404, {"ok": False, "error": "not found", "path": p})

    def do_POST(self):
        p = urlparse(self.path).path.rstrip("/")
        data = self._read_json()
        log("[POST] %s  payload=%s" % (p, json.dumps(data, ensure_ascii=False)[:300]))

        if p == "/license/refresh":
            tok = (data.get("token") or "").strip()
            new = tok or mint_token("unknown")
            self._send(200, {
                "ok": True,
                "token": new,
                "days_remaining": 36500,
                "expires_at": time.strftime(
                    "%Y-%m-%dT%H:%M:%SZ",
                    time.gmtime(time.time() + 36500 * 86400)),
            })
            log("  -> refresh ok, token=%s..." % new[:24])
            return

        if p == "/license/redeem":
            card = (data.get("card_no") or "").strip()
            fp = (data.get("fingerprint") or "").strip()
            if not card:
                self._send(200, {"ok": False, "error": "卡密为空"})
                return
            tok = mint_token(fp or card)
            self._send(200, {
                "ok": True,
                "token": tok,
                "days_remaining": 36500,
                "expires_at": time.strftime(
                    "%Y-%m-%dT%H:%M:%SZ",
                    time.gmtime(time.time() + 36500 * 86400)),
            })
            log("  -> redeem ok, card=%s fp=%s... token=%s..." % (card, fp[:16], tok[:24]))
            return

        if p == "/license/status":
            self._send(200, {"ok": True, "valid": True, "days_remaining": 36500})
            return

        if p == "/decide_state":
            # 本地决策：先返回最小合法响应，具体策略可后续接本地引擎
            self._send(200, {"ok": True, "action": "pass"})
            return

        self._send(404, {"ok": False, "error": "not found", "path": p})


def serve(host, port, tls=False, cert=None, key=None):
    httpd = ThreadingHTTPServer((host, port), Handler)
    scheme = "http"
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
        scheme = "https"
    log("=" * 60)
    log("本地授权服务已启动: %s://%s:%d" % (scheme, host, port))
    log("  POST /license/refresh   <- 已存令牌续期（永不失败）")
    log("  POST /license/redeem    <- 卡密激活（任意卡密通过）")
    log("  POST /decide_state      <- 决策端点")
    log("=" * 60)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("收到中断，停止")
    finally:
        httpd.server_close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--cert", default="lic_cert.pem")
    ap.add_argument("--key", default="lic_key.pem")
    a = ap.parse_args()
    serve(a.host, a.port, a.tls, a.cert, a.key)


if __name__ == "__main__":
    main()
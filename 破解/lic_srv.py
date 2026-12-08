#!/user/bin/env python
# -*- coding: utf-8 -*-
"""lic_srv.py — 本地授权服务，顶替 license.mahjong-bot.com

协议（来自 mahjong_license.pyd 的分析）：
    POST /license/status
    请求体：{"token": "<credential>"}
    响应体：{"valid": true, "days_remaining": N, "expires_at": "<ISO8601>",
             "device_id": "<sha256>", "token": "<token>", "error": ""}

用法：
    python lic_srv.py --port 8123

然后客户端这样调：
    mahjong_license.verify(token, "http://127.0.0.1:8123/license/status", strict_tls=False)
"""
import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

# 从 pyd 现取 device_id，避免手抄错
try:
    sys.path.insert(0, r"D:\EDY_桌面\MAJIANG\破解\runtime\normal-login\_internal")
    import mahjong_license as _ml
except Exception:
    _ml = None

DAYS = 3650


def device_id():
    if _ml is not None:
        try:
            return _ml.get_device_id()
        except Exception:
            pass
    # fallback：SHA256(MAC)，pyd 文档里写的算法
    import hashlib
    import uuid
    mac = uuid.getnode()
    return hashlib.sha256(("%012x" % mac).encode()).hexdigest()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))
        sys.stderr.flush()

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _grant(self, token):
        exp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + DAYS * 86400))
        return {
            "valid": True,
            "days_remaining": DAYS,
            "expires_at": exp,
            "device_id": device_id(),
            "token": token or "LOCAL",
            "error": "",
        }

    def do_POST(self):
        p = urlparse(self.path).path
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            body = {}

        token = (body.get("token") or body.get("credential")
                 or body.get("device_token") or body.get("card_no") or "")

        if p in ("/license/status", "/api/v1/verify", "/verify",
                 "/license/verifyDevice", "/distribution/mahjong/verifyDevice"):
            self._json(self._grant(token))
        elif p in ("/license/redeem", "/license/applyLicense",
                   "/distribution/mahjong/applyLicense"):
            self._json(self._grant(token or "LOCAL"))
        elif p == "/license/refresh":
            self._json(self._grant(token))
        else:
            self._json({"ok": 0, "error": "not found"}, 404)

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/health", "/"):
            self._json({"ok": 1, "service": "local-license", "ts": int(time.time()),
                        "device_id": device_id()})
        else:
            self._json({"ok": 0, "error": "not found"}, 404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    srv = HTTPServer((a.host, a.port), Handler)
    print("[*] local license server on http://%s:%d" % (a.host, a.port))
    print("    device_id = %s" % device_id())
    print("    端点: POST /license/status  (/api/v1/verify 同义)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
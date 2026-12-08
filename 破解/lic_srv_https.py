#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""lic_srv_https.py — 本地 HTTPS 授权服务，顶替 license.mahjong-bot.com

前置：
    1. hosts 里有   127.0.0.1 license.mahjong-bot.com
    2. 有 lic_cert.pem / lic_key.pem（自签，CN=license.mahjong-bot.com）
    3. 客户端调用时 strict_tls=False（跳过证书链校验）

协议：
    POST /api/v1/verify   （也接受 /license/status）
    请求：{"token": "<credential>"}
    响应：{"valid": true, "days_remaining": N, "expires_at": "<ISO8601>",
           "device_id": "<sha256>", "token": "<token>", "error": ""}

用法：
    python lic_srv_https.py            # 443 端口，需要管理员
    python lic_srv_https.py --port 8443
"""
import argparse
import json
import os
import ssl
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
CERT = os.path.join(HERE, "lic_cert.pem")
KEY = os.path.join(HERE, "lic_key.pem")
DAYS = 3650

try:
    sys.path.insert(0, os.path.join(HERE, "runtime", "normal-login", "_internal"))
    import mahjong_license as _ml
except Exception:
    _ml = None


def device_id():
    if _ml is not None:
        try:
            return _ml.get_device_id()
        except Exception:
            pass
    import hashlib
    import uuid
    return hashlib.sha256(("%012x" % uuid.getnode()).encode()).hexdigest()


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
        return {
            "valid": True,
            "days_remaining": DAYS,
            "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                        time.gmtime(time.time() + DAYS * 86400)),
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

        if p in ("/api/v1/verify", "/license/status", "/verify",
                 "/license/verifyDevice", "/distribution/mahjong/verifyDevice",
                 "/license/refresh", "/license/redeem",
                 "/license/applyLicense", "/distribution/mahjong/applyLicense"):
            self._json(self._grant(token))
        else:
            self._json({"ok": 0, "error": "not found"}, 404)

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/health", "/"):
            self._json({"ok": 1, "service": "local-license-https",
                        "device_id": device_id(), "ts": int(time.time())})
        else:
            self._json({"ok": 0, "error": "not found"}, 404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()

    if not (os.path.exists(CERT) and os.path.exists(KEY)):
        print("[X] 缺证书：%s / %s" % (CERT, KEY))
        return 1

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, KEY)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    srv = HTTPServer((a.host, a.port), Handler)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)

    print("[*] HTTPS 授权服务 https://%s:%d" % (a.host, a.port))
    print("    device_id = %s" % device_id())
    print("    证书 CN = license.mahjong-bot.com")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
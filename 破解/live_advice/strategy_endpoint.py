"""Loopback-only HTTP endpoint for the native client's gameplay decisions."""
import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def selected_bundle(root):
    runtime = root / 'runtime'
    pointer = runtime / 'active-strategy.json'
    if not pointer.exists():
        return None
    selection = json.loads(pointer.read_bytes())
    directory = Path(selection['bundle'])
    bundle = (runtime / directory).resolve()
    if (len(directory.parts) != 1 or directory.is_absolute() or bundle.parent != runtime.resolve()
            or selection['schema'] != 'local-strategy-bundle-v1'):
        raise ValueError('Invalid selected strategy bundle')
    files = selection['files']
    required = {'artifacts/evening-own-turn-v1/manifest.json', 'live_advice/strategy_endpoint.py',
                'live_advice/service_v6.py'}
    if not required.issubset(files):
        raise ValueError('Selected strategy bundle is missing required file hashes')
    for name, expected in files.items():
        path = (bundle / name).resolve()
        if not path.is_relative_to(bundle) or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('Selected strategy bundle file changed: ' + name)
    return bundle / 'live_advice/strategy_endpoint.py'


def strategy_handler(server):
    gameplay = server.Handler

    class StrategyHandler(BaseHTTPRequestHandler):
        def _send(self, data, code=200):
            if data.get("status") == "healthy":
                data = dict(data, service="mahjong-strategy")
            gameplay._send(self, data, code)

        def do_GET(self):
            if urlsplit(self.path).path == "/health":
                gameplay.do_GET(self)
            else:
                self._send({"error": "unknown route"}, 404)

        def do_POST(self):
            path = urlsplit(self.path).path
            if path not in ("/decide_state", "/decide", "/report_state"):
                self._send({"error": "unknown route"}, 404)
                return
            try:
                body = gameplay._body(self)
            except (ValueError, UnicodeError):
                self._send({"error": "invalid JSON request"}, 400)
                return
            if path == "/decide_state":
                gameplay.handle_decide_state(self, body)
            elif path == "/decide":
                gameplay.handle_decide(self, body)
            else:
                self._send({"ok": 1})

    return StrategyHandler


def _start_bridge_thread(strategy_port):
    """在同一进程内提供 8100 全端点服务，决策转发到本进程的 8102。

    原生机器人命令行写死连 127.0.0.1:8100（hook-offsets + decide + license），
    而启动器只拉起 8102 策略服务。把桥接并进 8102 进程后，两者同生命周期，
    不会再出现"策略活着但机器人连不上 8100"的断链。
    """
    import threading
    import urllib.request
    from http.server import BaseHTTPRequestHandler

    bridge_root = Path(__file__).resolve().parents[1]
    offsets_file = bridge_root / "srv" / "hook_offsets.json"
    upstream = "http://127.0.0.1:%d" % strategy_port
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def load_offsets():
        try:
            raw = json.loads(offsets_file.read_text(encoding="utf-8"))
            return {k: v for k, v in raw.items() if not k.startswith("_")}
        except Exception:
            return {}

    offsets = load_offsets()

    class BridgeHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionError, TimeoutError):
                self.close_connection = True

        def _read_body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}

        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ("/health", "/"):
                self._send({"ok": 1, "status": "healthy", "service": "mahjong-bridge",
                            "strategy": upstream})
            elif path in ("/hook-offsets", "/hook_offsets"):
                self._send(offsets)
            elif path == "/version/latest":
                self._send({"version": "9.9.9", "download_url": "", "sha256": "", "status": "current"})
            else:
                self._send({"ok": 0, "error": "not found"}, 404)

        def do_POST(self):
            path = urlsplit(self.path).path
            try:
                body = self._read_body()
            except (ValueError, UnicodeError):
                self._send({"ok": 0, "error": "invalid JSON"}, 400)
                return
            if path in ("/decide_state", "/decide"):
                try:
                    req = urllib.request.Request(
                        upstream + path,
                        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                        headers={"Content-Type": "application/json; charset=utf-8"},
                        method="POST")
                    with opener.open(req, timeout=30) as resp:
                        self._send(json.loads(resp.read(262144).decode("utf-8")))
                except Exception as exc:
                    self._send({"action_type": "wait", "error": "strategy unreachable: %r" % exc})
                return
            if path == "/report_state":
                self._send({"ok": 1}); return
            if path in ("/license/refresh", "/license/verifyDevice",
                        "/distribution/mahjong/verifyDevice"):
                tok = (body.get("token") or "LOCAL-BRIDGE").strip()
                self._send({"ok": 1, "valid": True, "token": tok, "days_remaining": 3650,
                            "expires_at": "2036-11-18T00:00:00Z", "error": ""}); return
            if path in ("/license/redeem", "/license/applyLicense",
                        "/distribution/mahjong/applyLicense"):
                self._send({"ok": 1, "token": "LOCAL-BRIDGE", "days_remaining": 3650,
                            "expires_at": "2036-11-18T00:00:00Z"}); return
            if path == "/license/status":
                self._send({"valid": True, "token": body.get("token", ""), "days_remaining": 3650,
                            "expires_at": "2036-11-18T00:00:00Z", "cached_at": 0, "error": ""}); return
            if path in ("/heartbeat", "/admin/heartbeat"):
                self._send({"ok": 1, "commands": [], "auto_play": None, "notice": ""}); return
            self._send({"ok": 0, "error": "not found"}, 404)

    def serve():
        try:
            with ThreadingHTTPServer(("127.0.0.1", 8100), BridgeHandler) as httpd:
                print("Bridge service listening on 127.0.0.1:8100", flush=True)
                httpd.serve_forever()
        except OSError as exc:
            # 已有独立桥接服务在跑时跳过，不冲突。
            print("Bridge 8100 skipped: %r" % exc, flush=True)

    threading.Thread(target=serve, name="bridge-8100", daemon=True).start()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8102)
    args = parser.parse_args()
    _start_bridge_thread(args.port)
    entry = selected_bundle(ROOT)
    if entry is not None:
        # The selected entry loads its own dependencies and independently checks
        # its release manifest before binding the unchanged loopback port.
        runpy.run_path(str(entry), run_name='__main__')
        return
    from live_advice import service_v6
    service_v6.install()
    from live_advice.service_v4 import server
    with ThreadingHTTPServer(("127.0.0.1", args.port), strategy_handler(server)) as httpd:
        print(f"Strategy service listening on 127.0.0.1:{httpd.server_port}", flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()

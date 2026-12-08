#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
reload_offsets.py — 热重载 hook_offsets.json（不重启 8100 服务）。

原理: 用同一个 HTTP 端点做控制面 —— POST /admin/reload-offsets
      服务端重新读 hook_offsets.json 并替换内存表。

用法:
    python reload_offsets.py
    python reload_offsets.py --port 8100
"""
import argparse
import json
import urllib.request


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    a = ap.parse_args()

    url = "http://127.0.0.1:%d/admin/reload-offsets" % a.port
    req = urllib.request.Request(url, data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    # 显式不读代理
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=5) as r:
            body = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print("[X] 重载失败:", e)
        return 1

    print("[+] 重载完成，共 %d 个版本:" % body.get("count", 0))
    for k, v in sorted(body.get("offsets", {}).items()):
        if isinstance(v, dict):
            print("    %-8s %s  abi=%s hdr=%s" % (k, v.get("offset"), v.get("abi"), v.get("hdr_check")))
        else:
            print("    %-8s %s" % (k, v))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
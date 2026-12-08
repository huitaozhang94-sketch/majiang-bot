#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通过 api.github.com 的 Git Data API 上传本地 git 基线到 GitHub 仓库。
适用场景：github.com:443 被出口代理拦截（CONNECT 502），git push 不可用。

特性：
  * blob 上传带断点缓存（.blob_cache.json），中断后可续跑
  * 全局限速 + 403 secondary rate limit 指数退避（读 Retry-After）
  * 已上传 blob 不重复请求

用法:
    python .upload_api.py --dry-run
    python .upload_api.py --token ghp_xxx
"""
import os
import sys
import json
import time
import base64
import argparse
import subprocess
import threading
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "https://api.github.com"
REPO_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(REPO_DIR, ".blob_cache.json")


def git(*args, binary=False):
    out = subprocess.run(["git", "-C", REPO_DIR] + list(args), check=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out.stdout if binary else out.stdout.decode("utf-8", "replace")


def list_files():
    raw = git("ls-files", "-s", "-z", binary=True)
    items = []
    for chunk in raw.split(b"\x00"):
        if not chunk:
            continue
        meta, path = chunk.split(b"\t", 1)
        mode, sha, _stage = meta.decode().split()
        items.append((path.decode("utf-8", "surrogateescape"), mode, sha))
    return items


def read_blobs(shas):
    stdin = ("\n".join(shas) + "\n").encode()
    p = subprocess.run(["git", "-C", REPO_DIR, "cat-file", "--batch"], input=stdin,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    data = p.stdout
    pos, out = 0, {}
    while pos < len(data):
        nl = data.index(b"\n", pos)
        header = data[pos:nl].decode("utf-8", "replace")
        pos = nl + 1
        parts = header.split()
        if len(parts) == 3 and parts[1] == "blob":
            size = int(parts[2])
            out[parts[0]] = data[pos:pos + size]
            pos += size + 1
    return out


class Limiter:
    """令牌桶：控制每秒请求数，避免触发 secondary rate limit"""

    def __init__(self, rate):
        self.interval = 1.0 / max(rate, 0.1)
        self.next = time.time()
        self.lock = threading.Lock()

    def wait(self):
        with self.lock:
            now = time.time()
            if now < self.next:
                time.sleep(self.next - now)
                now = time.time()
            self.next = max(self.next, now) + self.interval


class Api:
    def __init__(self, token, owner, repo, rate=3.0):
        self.token = token
        self.base = f"{API}/repos/{owner}/{repo}"
        self.limiter = Limiter(rate)
        self.lock = threading.Lock()

    def call(self, method, url, payload=None, retries=8, quiet=False):
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "majiang-bot-uploader",
            "Content-Type": "application/json",
        }
        full = url if url.startswith("http") else self.base + url
        last = None
        for i in range(retries):
            self.limiter.wait()
            req = urllib.request.Request(full, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    return json.loads(r.read().decode() or "{}")
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")
                last = f"HTTP {e.code} {detail[:200]}"
                ra = e.headers.get("Retry-After")
                if e.code in (403, 429) and ("rate limit" in detail or "abuse" in detail):
                    wait = int(ra) if ra and str(ra).isdigit() else min(120, 15 * (i + 1))
                    if not quiet:
                        print(f"        [限速] 等待 {wait}s 后重试 ({i+1}/{retries})", flush=True)
                    time.sleep(wait)
                    continue
                if e.code >= 500 and i < retries - 1:
                    time.sleep(5 * (i + 1))
                    continue
                raise RuntimeError(f"{method} {full} -> {last}")
            except Exception as e:
                last = str(e)
                if i < retries - 1:
                    time.sleep(3 * (i + 1))
                    continue
                raise RuntimeError(f"{method} {full} -> {last}")
        raise RuntimeError(last)


def load_cache():
    if os.path.exists(CACHE):
        try:
            return json.load(open(CACHE, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(c):
    tmp = CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f)
    os.replace(tmp, CACHE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", default="huitaozhang94-sketch")
    ap.add_argument("--repo", default="majiang-bot")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    ap.add_argument("--branch", default="main")
    ap.add_argument("--message", default="202612-V1 baseline: 四川麻将自动化软件基线")
    ap.add_argument("--tag", default="202612-V1")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--rate", type=float, default=3.0)
    args = ap.parse_args()

    files = list_files()
    print(f"[1/6] 本地基线文件数: {len(files)}", flush=True)

    if args.dry_run:
        blobs = read_blobs(sorted({f[2] for f in files}))
        size = sum(len(v) for v in blobs.values())
        print(f"[dry-run] blob 去重数: {len(blobs)} / 总字节: {size:,} ({size/1048576:.2f} MB)")
        return 0

    if not args.token:
        print("缺少 token：设置 GITHUB_TOKEN 或 --token 传入。")
        return 2

    api = Api(args.token, args.owner, args.repo, rate=args.rate)
    who = api.call("GET", f"{API}/user")
    print(f"[2/6] 认证身份: {who.get('login')}", flush=True)

    try:
        ref = api.call("GET", f"/git/ref/heads/{args.branch}")
        base_commit = ref["object"]["sha"]
        base_tree = api.call("GET", f"/git/commits/{base_commit}")["tree"]["sha"]
    except RuntimeError:
        base_commit, base_tree = None, None
    print(f"[3/6] 远端基线 commit={str(base_commit)[:12]} tree={str(base_tree)[:12]}", flush=True)

    shas = sorted({f[2] for f in files})
    blobs = read_blobs(shas)
    print(f"[4/6] 本地 blob {len(blobs)} 个 / {sum(len(v) for v in blobs.values())/1048576:.2f} MB", flush=True)

    cache = load_cache()
    # git 对象是内容寻址：GitHub 上的 blob sha 与本地 git blob sha 完全相同。
    # 先假定全部已存在（上一轮已传过 ~694 个），逐个探测，只补缺的。
    for s in shas:
        cache.setdefault(s, s)
    print(f"      探测远端已有 blob（{len(shas)} 个）", flush=True)

    def exists(sha):
        try:
            api.call("GET", f"/git/blobs/{sha}", quiet=True, retries=4)
            return sha, True
        except RuntimeError as e:
            if "HTTP 404" in str(e):
                return sha, False
            raise

    present, absent = 0, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(exists, s) for s in shas]
        for i, f in enumerate(as_completed(futs), 1):
            sha, ok = f.result()
            if ok:
                present += 1
            else:
                absent.append(sha)
            if i % 100 == 0:
                print(f"        探测 {i}/{len(shas)}  已有={present} 缺={len(absent)}", flush=True)
    for s in absent:
        cache.pop(s, None)
    todo = absent
    print(f"      远端已有 {present}，待补传 {len(todo)}", flush=True)

    done = [0]
    errors = []

    def up(sha):
        b64 = base64.b64encode(blobs[sha]).decode()
        r = api.call("POST", "/git/blobs", {"content": b64, "encoding": "base64"})
        cache[sha] = r["sha"]
        done[0] += 1
        if done[0] % 25 == 0:
            with api.lock:
                save_cache(dict(cache))
            print(f"        blob {done[0]}/{len(todo)}", flush=True)

    if todo:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(up, s) for s in todo]
            for f in as_completed(futs):
                try:
                    f.result()
                except Exception as e:
                    errors.append(str(e))
        save_cache(dict(cache))

    missing = [s for s in shas if s not in cache]
    if missing:
        print(f"[!] 仍缺 {len(missing)} 个 blob，重跑本脚本会续传。样例错误：{errors[:1]}")
        return 3
    print(f"[5/6] blob 全部就绪（{len(cache)}）", flush=True)

    entries = [{"path": p, "mode": m, "type": "blob", "sha": cache[s]} for p, m, s in files]
    payload = {"tree": entries}
    if base_tree:
        payload["base_tree"] = base_tree
    tree = api.call("POST", "/git/trees", payload)
    print(f"      tree: {tree['sha']}", flush=True)

    cp = {"message": args.message, "tree": tree["sha"]}
    if base_commit:
        cp["parents"] = [base_commit]
    commit = api.call("POST", "/git/commits", cp)
    print(f"      commit: {commit['sha']}", flush=True)

    try:
        api.call("PATCH", f"/git/refs/heads/{args.branch}", {"sha": commit["sha"], "force": True})
    except RuntimeError:
        api.call("POST", "/git/refs", {"ref": f"refs/heads/{args.branch}", "sha": commit["sha"]})

    if args.tag:
        try:
            api.call("POST", "/git/refs", {"ref": f"refs/tags/{args.tag}", "sha": commit["sha"]})
        except RuntimeError as e:
            print(f"      标签: {str(e)[:100]}")

    print("[6/6] 校验远端", flush=True)
    head = api.call("GET", f"/commits/{args.branch}")
    cnt = api.call("GET", f"/git/trees/{head['commit']['tree']['sha']}?recursive=1")
    print(f"      {args.branch} -> {head['sha']}")
    print(f"      远端文件数: {len(cnt.get('tree', []))}")
    print(f"      {head['html_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

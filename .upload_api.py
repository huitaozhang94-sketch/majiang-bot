#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
通过 api.github.com 的 Git Data API 上传本地 git 基线到 GitHub 仓库。
用途：当 github.com:443 被出口代理拦截（CONNECT 502）时，改用 api.github.com 通道推送。

用法:
    python .upload_api.py --dry-run
    set GITHUB_TOKEN=ghp_xxx  &&  python .upload_api.py
    python .upload_api.py --token ghp_xxx --owner huitaozhang94-sketch --repo majiang-bot
"""
import os
import sys
import json
import time
import base64
import argparse
import subprocess
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

API = "https://api.github.com"
REPO_DIR = os.path.dirname(os.path.abspath(__file__))


def git(*args, binary=False):
    out = subprocess.run(["git", "-C", REPO_DIR] + list(args), check=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out.stdout if binary else out.stdout.decode("utf-8", "replace")


def list_files():
    """返回 [(path, mode, blob_sha)]"""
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
    """用 git cat-file --batch 一次性读出全部 blob 内容 -> {sha: bytes}"""
    stdin = ("\n".join(shas) + "\n").encode()
    p = subprocess.run(["git", "-C", REPO_DIR, "cat-file", "--batch"], input=stdin,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    data = p.stdout
    pos = 0
    out = {}
    while pos < len(data):
        nl = data.index(b"\n", pos)
        header = data[pos:nl].decode("utf-8", "replace")
        pos = nl + 1
        parts = header.split()
        if len(parts) == 3 and parts[1] == "blob":
            size = int(parts[2])
            out[parts[0]] = data[pos:pos + size]
            pos += size + 1  # 内容尾部换行
        elif parts and parts[-1] == "missing":
            continue
    return out


class Api:
    def __init__(self, token, owner, repo):
        self.token = token
        self.owner = owner
        self.repo = repo
        self.base = f"{API}/repos/{owner}/{repo}"

    def call(self, method, url, payload=None, retries=4):
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "majiang-bot-uploader",
            "Content-Type": "application/json",
        }
        last = None
        for i in range(retries):
            req = urllib.request.Request(url if url.startswith("http") else self.base + url,
                                         data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.loads(r.read().decode() or "{}")
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:400]
                last = f"HTTP {e.code} {detail}"
                if e.code in (403, 429, 500, 502, 503) and i < retries - 1:
                    time.sleep(2 + 3 * i)
                    continue
                raise RuntimeError(f"{method} {url} -> {last}")
            except Exception as e:  # 网络类
                last = str(e)
                if i < retries - 1:
                    time.sleep(2 + 3 * i)
                    continue
                raise RuntimeError(f"{method} {url} -> {last}")
        raise RuntimeError(last)


def get_base(api):
    try:
        ref = api.call("GET", "/git/ref/heads/main")
        commit_sha = ref["object"]["sha"]
        commit = api.call("GET", f"/git/commits/{commit_sha}")
        return commit_sha, commit["tree"]["sha"]
    except RuntimeError:
        return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", default="huitaozhang94-sketch")
    ap.add_argument("--repo", default="majiang-bot")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    ap.add_argument("--branch", default="main")
    ap.add_argument("--message", default="202612-V1 baseline: 四川麻将自动化软件基线")
    ap.add_argument("--tag", default="202612-V1")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    files = list_files()
    total_bytes = sum(1 for _ in files)
    print(f"[1/6] 本地基线文件数: {len(files)}")

    if args.dry_run:
        blobs = read_blobs(sorted({f[2] for f in files}))
        size = sum(len(v) for v in blobs.values())
        print(f"[dry-run] blob 去重数: {len(blobs)} / 总字节: {size:,} ({size/1048576:.2f} MB)")
        top = {}
        for p, _m, _s in files:
            k = p.split("/")[0] if "/" in p else "(root)"
            top[k] = top.get(k, 0) + 1
        for k, v in sorted(top.items(), key=lambda x: -x[1])[:12]:
            print(f"        {v:5d}  {k}")
        return 0

    if not args.token:
        print("缺少 token：请设置环境变量 GITHUB_TOKEN 或用 --token 传入。")
        return 2

    api = Api(args.token, args.owner, args.repo)

    who = api.call("GET", f"{API}/user")
    print(f"[2/6] 认证身份: {who.get('login')}")

    base_commit, base_tree = get_base(api)
    print(f"[3/6] 远端基线 commit={str(base_commit)[:12]} tree={str(base_tree)[:12]}")

    shas = sorted({f[2] for f in files})
    blobs = read_blobs(shas)
    print(f"[4/6] 读取 blob {len(blobs)} 个，共 {sum(len(v) for v in blobs.values())/1048576:.2f} MB")

    sha_map = {}
    done = [0]
    lock_errors = []

    def up(sha):
        b64 = base64.b64encode(blobs[sha]).decode()
        r = api.call("POST", "/git/blobs", {"content": b64, "encoding": "base64"})
        sha_map[sha] = r["sha"]
        done[0] += 1
        if done[0] % 50 == 0 or done[0] == len(shas):
            print(f"        blob 上传 {done[0]}/{len(shas)}")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(up, s) for s in shas]
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as e:
                lock_errors.append(str(e))
    if lock_errors:
        print("上传失败数:", len(lock_errors))
        for e in lock_errors[:5]:
            print("  ", e)
        return 3

    entries = [{"path": p, "mode": m, "type": "blob", "sha": sha_map[s]} for p, m, s in files]
    payload = {"tree": entries}
    if base_tree:
        payload["base_tree"] = base_tree
    tree = api.call("POST", "/git/trees", payload)
    print(f"[5/6] 远端 tree: {tree['sha']}")

    cp = {"message": args.message, "tree": tree["sha"]}
    if base_commit:
        cp["parents"] = [base_commit]
    commit = api.call("POST", "/git/commits", cp)
    print(f"      commit: {commit['sha']}")

    try:
        api.call("PATCH", f"/git/refs/heads/{args.branch}", {"sha": commit["sha"], "force": True})
    except RuntimeError:
        api.call("POST", "/git/refs", {"ref": f"refs/heads/{args.branch}", "sha": commit["sha"]})

    if args.tag:
        try:
            api.call("POST", "/git/refs", {"ref": f"refs/tags/{args.tag}", "sha": commit["sha"]})
        except RuntimeError as e:
            print("      标签已存在或创建失败:", str(e)[:120])

    print("[6/6] 校验远端 HEAD")
    head = api.call("GET", f"/commits/{args.branch}")
    print(f"      {args.branch} -> {head['sha'][:12]}  {head['commit']['message'].splitlines()[0]}")
    print(f"      {head['html_url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

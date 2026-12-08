#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
01_unpack.py — 从 自动麻将-V3.zip 摆出可运行目录，定位关键 pyd。

用法:
    python 01_unpack.py
输出:
    ../解包/WeileMahjongBot/   （完整可运行目录）
    ../解包/WeileMahjongBot/_internal/*.pyd
"""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ZIP = os.path.join(ROOT, "自动麻将-V3.zip")
OUT = os.path.join(ROOT, "解包", "WeileMahjongBot")

KEY_FILES = [
    "WeileMahjongBot.exe",
    "start.bat",
    "setup_defender_exclusion.bat",
]

KEY_PYD = [
    "_internal/mahjong_license.pyd",
    "_internal/core.pyd",
    "_internal/utils.pyd",
    "_internal/decoder.pyd",
    "_internal/state.pyd",
    "_internal/python312.dll",
    "_internal/python3.dll",
    "WeileMahjongBot.exe_extracted/main.pyc",
]


def log(*a):
    print(*a, flush=True)


def main():
    if not os.path.exists(ZIP):
        log("[!] 找不到压缩包:", ZIP)
        sys.exit(1)

    os.makedirs(OUT, exist_ok=True)
    z = zipfile.ZipFile(ZIP)
    names = z.namelist()
    log("[*] 压缩包条目数:", len(names))

    # 全量解包（用正斜杠修正反斜杠路径）
    done = 0
    for info in z.infolist():
        rel = info.filename.replace("\\", "/")
        if rel.endswith("/"):
            continue
        dst = os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with z.open(info) as src, open(dst, "wb") as f:
            f.write(src.read())
        done += 1
        if done % 500 == 0:
            log("    已解出", done, "个文件")
    log("[*] 解包完成:", done, "个文件 ->", OUT)

    # 校验关键文件
    log("\n[*] 关键文件:")
    for rel in KEY_FILES + KEY_PYD:
        p = os.path.join(OUT, rel.replace("/", os.sep))
        ok = os.path.exists(p)
        size = os.path.getsize(p) if ok else 0
        log("   %-46s %s %s" % (rel, "OK " if ok else "MISS", size))


if __name__ == "__main__":
    main()
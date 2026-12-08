#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
03_patch_license.py — 把原生 mahjong_license.pyd 换成纯 Python 等价实现。

做的三件事:
    1) _internal/mahjong_license.pyd  ->  _internal/mahjong_license.pyd.bak
    2) 复制 stub/mahjong_license.py   ->  _internal/mahjong_license.py
    3) 复制 stub/mahjong_license.py   ->  _internal/ 下其他会被 import 的位置
       （PyInstaller onedir 只查 sys.path，_internal 就是 sys.path[0]）

先决条件:
    已跑 01_unpack.py、02_dump_key.py

用法:
    python 03_patch_license.py [--restore]
    --restore  回滚（.pyd.bak 换回原名，删除 .py）
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INTERNAL = os.path.join(ROOT, "解包", "WeileMahjongBot", "_internal")
STUB = os.path.join(HERE, "stub", "mahjong_license.py")

PYD = os.path.join(INTERNAL, "mahjong_license.pyd")
BAK = PYD + ".bak"
PY = os.path.join(INTERNAL, "mahjong_license.py")


def log(*a):
    print(*a, flush=True)


def restore():
    if os.path.exists(BAK):
        if os.path.exists(PYD):
            os.remove(PYD)
        shutil.move(BAK, PYD)
        log("[+] 已回滚 pyd")
    if os.path.exists(PY):
        os.remove(PY)
        log("[+] 已删除 mahjong_license.py")
    else:
        log("[*] 无 stub 需要删除")


def patch():
    if not os.path.exists(PYD) and not os.path.exists(BAK):
        log("[!] 找不到 pyd:", PYD)
        sys.exit(1)
    if not os.path.exists(STUB):
        log("[!] 找不到 stub:", STUB)
        sys.exit(1)

    if os.path.exists(PYD):
        if os.path.exists(BAK):
            os.remove(BAK)
        shutil.move(PYD, BAK)
        log("[+] pyd 已备份 ->", os.path.basename(BAK))

    shutil.copy2(STUB, PY)
    log("[+] stub 已就位 ->", PY)

    stub_dir = os.path.dirname(STUB)
    for extra in ("aesgcm_min.py",):
        src = os.path.join(stub_dir, extra)
        if os.path.exists(src):
            dst = os.path.join(INTERNAL, extra)
            shutil.copy2(src, dst)
            log("[+] 附带依赖 ->", dst)

    # 校验：用系统 3.12 解释器把 _internal 当 sys.path 首项
    log("\n[*] 校验:")
    import subprocess
    py312 = _find_py312()
    if not py312:
        log("    [跳过] 未找到 Python 3.12（pyd/py 均需 3.12 ABI）")
        return
    code = (
        "import sys; sys.path.insert(0, r'%s');"
        "import mahjong_license as m;"
        "print('    get_device_id :', m.get_device_id());"
        "print('    self_check    :', m.self_check());"
        "print('    decrypt_model :', len(m.decrypt_model(r'%s')))"
        % (INTERNAL, os.path.join(INTERNAL, "models", "sichuan", "weile_best.enc"))
    )
    r = subprocess.run([py312, "-c", code], capture_output=True, text=True,
                       cwd=INTERNAL, encoding="utf-8", errors="replace")
    log(r.stdout.rstrip() or "    (无输出)")
    if r.returncode != 0:
        log("    [exit %d] %s" % (r.returncode, (r.stderr or "").strip()[-400:]))


def _find_py312():
    import glob
    cands = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python312\python.exe"),
        r"C:\Python312\python.exe",
    ]
    cands += sorted(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python31*\python.exe")),
                    reverse=True)
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def main():
    if "--restore" in sys.argv:
        restore()
        return
    patch()


if __name__ == "__main__":
    main()
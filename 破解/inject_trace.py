# -*- coding: utf-8 -*-
"""给 shim 插入调用栈记录（避免 heredoc 转义问题）"""
import io
import os
import py_compile

P = r"D:\EDY_桌面\MAJIANG\破解\runtime\normal-login\_internal\mahjong_license.py"

STACK_FN = '''
_TRACE_LOG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "logs", "call_stack.log")


def _stack(tag):
    """记录调用栈，找出是谁在调本模块。"""
    try:
        import traceback
        with open(_TRACE_LOG, "a", encoding="utf-8") as f:
            f.write("\\n===== %s =====\\n" % tag)
            f.write("".join(traceback.format_stack()[-14:]))
    except Exception:
        pass


'''

ANCHOR = '_KEY_RAW_HEX = "ac75a2cfdc1c6e90155a48cc46dfd4daaa42c031a426201e2ad2c83eff943b87"'

SIGS = [
    ("def get_device_id() -> str:", "get_device_id"),
    ("def get_cached_info() -> LicenseInfo:", "get_cached_info"),
    ("def verify(credential: str, server_url: str = DEFAULT_SERVER, strict_tls: bool = True) -> LicenseInfo:", "verify"),
    ("def self_check() -> bool:", "self_check"),
    ("def debug_probe() -> int:", "debug_probe"),
    ("def decrypt_model(enc_path: str) -> bytes:", "decrypt_model"),
    ("def file_readable(path: str) -> bool:", "file_readable"),
]


def main():
    s = io.open(P, encoding="utf-8").read()
    if "_stack(" in s:
        print("已插桩过，跳过")
        return
    if ANCHOR not in s:
        print("!! 找不到锚点")
        return
    s = s.replace(ANCHOR, STACK_FN.lstrip("\n") + ANCHOR, 1)
    for sig, name in SIGS:
        if sig in s:
            s = s.replace(sig, sig + '\n    _stack("%s")' % name, 1)
            print("ok:", name)
        else:
            print("MISS:", name)
    io.open(P, "w", encoding="utf-8", newline="\n").write(s)
    py_compile.compile(P, doraise=True)
    print("compile OK")


if __name__ == "__main__":
    main()
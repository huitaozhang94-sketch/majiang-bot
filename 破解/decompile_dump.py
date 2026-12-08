# -*- coding: utf-8 -*-
"""反汇编 dump 出来的 code object"""
import dis
import io
import marshal
import os
import sys
import types

DUMP = r"D:\EDY_桌面\MAJIANG\破解\runtime\normal-login\logs\dump"

TARGETS = [
    "_stored_device_token",
    "_save_device_token",
    "_clear_device_token",
    "_license_post",
    "_redeem_card",
    "_refresh_device_token",
    "_prompt_card",
    "_alert",
    "_ensure_device_token",
]


def find(name):
    for fn in os.listdir(DUMP):
        if fn.endswith(".bin") and name in fn:
            yield fn, os.path.join(DUMP, fn)


def dump_one(fn, path, out):
    raw = open(path, "rb").read()
    try:
        co = marshal.loads(raw)
    except Exception as e:
        out.write("!! 反序列化失败 %s: %s\n" % (fn, e))
        return
    if not isinstance(co, types.CodeType):
        out.write("!! 不是 code object: %s\n" % fn)
        return
    out.write("\n" + "=" * 78 + "\n")
    out.write("### %s   (%s, line %s)\n" % (co.co_name, co.co_filename, co.co_firstlineno))
    out.write("### 参数: %s   局部变量: %s\n" % (co.co_varnames[:co.co_argcount], co.co_varnames))
    out.write("=" * 78 + "\n")
    # 常量表（字符串常量最有用）
    out.write("--- 常量表 ---\n")
    for i, c in enumerate(co.co_consts):
        if isinstance(c, types.CodeType):
            out.write("  [%d] <code %s line %s>\n" % (i, c.co_name, c.co_firstlineno))
        elif isinstance(c, str) and len(c) > 200:
            out.write("  [%d] str(%d) %r...\n" % (i, len(c), c[:200]))
        else:
            out.write("  [%d] %r\n" % (i, c))
    out.write("\n--- 字节码 ---\n")
    dis.dis(co, file=out, depth=0)
    # 内嵌的 code object 也反汇编
    for c in co.co_consts:
        if isinstance(c, types.CodeType):
            out.write("\n  >>> 内嵌函数 %s <<<\n" % c.co_name)
            dis.dis(c, file=out, depth=1)


def main():
    outpath = os.path.join(DUMP, "_disasm.txt")
    with io.open(outpath, "w", encoding="utf-8") as out:
        for t in TARGETS:
            found = list(find(t))
            if not found:
                out.write("\n!! 未找到: %s\n" % t)
                continue
            # 优先精确匹配文件名结尾
            best = found[0]
            for fn, p in found:
                if fn.endswith("_%s.bin" % t):
                    best = (fn, p)
                    break
            dump_one(best[0], best[1], out)
    print("已写出:", outpath, os.path.getsize(outpath), "bytes")


if __name__ == "__main__":
    main()
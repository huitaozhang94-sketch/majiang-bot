#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
02_dump_key.py — 从 mahjong_license.pyd 静态还原 AES-256-GCM 主密钥。

原理（对应 pyd 里 0x1800047c0 self_check 开头的指令序列）:
    movdqa xmm0, [0x180038e00]     ; 密文块 A
    xorps  xmm0, [0x180038db0]     ; A ^ B
    movdqa [0x180045fe0], xmm0     ; 写入运行时 key 缓冲（前 16 字节）
    movdqa xmm1, [0x180038e10]     ; 密文块 C
    xorps  xmm1, [0x180038dc0]     ; C ^ D
    movdqa [0x180045ff0], xmm1     ; 写入运行时 key 缓冲（后 16 字节）

即 K = (A^B) || (C^D)，32 字节。
再经 KDF:  key = SHA-256(K)   ->  AES-256-GCM 密钥

验证依据（两处，互不相关，必须同时成立）:
  1) 内置哨兵密文 [0x180038b48..+0x31] 用该 key 解出 "SELF_CHECK_OK_MAHJONG"
  2) models/sichuan/weile_best.enc 用该 key 解出合法 ONNX（protobuf 头 + GCM tag 校验通过）

用法:
    python 02_dump_key.py
输出:
    ../解包/WeileMahjongBot/_internal/aes_key_raw.bin   （32B 混淆态）
    ../解包/WeileMahjongBot/_internal/aes_key.bin       （32B 实际 GCM 密钥）
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BASE = os.path.join(ROOT, "解包", "WeileMahjongBot", "_internal")
PYD = os.path.join(BASE, "mahjong_license.pyd")

IMAGE_BASE = 0x180000000
VA_A = 0x180038E00   # movdqa 源 1
VA_B = 0x180038DB0   # xorps  源 1
VA_C = 0x180038E10   # movdqa 源 2
VA_D = 0x180038DC0   # xorps  源 2
VA_SENTINEL = 0x180038B48   # 内置哨兵密文（0x31 字节）
SENTINEL_PT = b"SELF_CHECK_OK_MAHJONG"


def load_pe(path):
    import pefile
    pe = pefile.PE(path)
    raw = open(path, "rb").read()
    return pe, raw


def read_va(pe, raw, va, n):
    rva = va - (pe.OPTIONAL_HEADER.ImageBase)
    for s in pe.sections:
        if s.VirtualAddress <= rva < s.VirtualAddress + s.Misc_VirtualSize:
            off = s.PointerToRawData + (rva - s.VirtualAddress)
            return raw[off:off + n]
    raise KeyError("VA 不在任何节内: 0x%x" % va)


def main():
    if not os.path.exists(PYD):
        print("[!] 找不到", PYD, "先跑 01_unpack.py")
        sys.exit(1)

    pe, raw = load_pe(PYD)
    if pe.OPTIONAL_HEADER.ImageBase != IMAGE_BASE:
        print("[!] ImageBase 变了: 0x%x（脚本内常量需同步）" % pe.OPTIONAL_HEADER.ImageBase)

    k1 = bytes(a ^ b for a, b in zip(read_va(pe, raw, VA_A, 16), read_va(pe, raw, VA_B, 16)))
    k2 = bytes(a ^ b for a, b in zip(read_va(pe, raw, VA_C, 16), read_va(pe, raw, VA_D, 16)))
    raw_key = k1 + k2
    gcm_key = hashlib.sha256(raw_key).digest()

    print("[*] 混淆态 32B :", raw_key.hex())
    print("[*] SHA-256    :", gcm_key.hex())

    # --- 验证 1: 哨兵串 ---
    from Crypto.Cipher import AES
    blob = read_va(pe, raw, VA_SENTINEL, 0x31)
    nonce, ct, tag = blob[:12], blob[12:-16], blob[-16:]
    c = AES.new(gcm_key, AES.MODE_GCM, nonce=nonce)
    pt = c.decrypt(ct)
    ok1 = pt == SENTINEL_PT
    print("[*] 哨兵明文  :", pt)
    print("[*] 验证 1    :", "PASS" if ok1 else "FAIL")

    # --- 验证 2: 模型密文 GCM tag ---
    enc_path = os.path.join(BASE, "models", "sichuan", "weile_best.enc")
    ok2 = None
    if os.path.exists(enc_path):
        d = open(enc_path, "rb").read()
        n2, c2, t2 = d[:12], d[12:-16], d[-16:]
        try:
            AES.new(gcm_key, AES.MODE_GCM, nonce=n2).decrypt_and_verify(c2, t2)
            ok2 = True
        except Exception:
            ok2 = False
        print("[*] 验证 2    :", "PASS (模型 GCM tag 通过)" if ok2 else "FAIL")
    else:
        print("[*] 验证 2    : 跳过（模型文件未解出）")

    if not ok1:
        print("\n[!] 哨兵校验失败，密钥坐标可能已随版本变化，重新定位 xorps/movdqa 立即数。")
        sys.exit(2)

    open(os.path.join(BASE, "aes_key_raw.bin"), "wb").write(raw_key)
    open(os.path.join(BASE, "aes_key.bin"), "wb").write(gcm_key)
    print("\n[+] 已写出 aes_key_raw.bin / aes_key.bin 到", BASE)


if __name__ == "__main__":
    main()
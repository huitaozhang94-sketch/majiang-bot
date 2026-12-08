#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aesgcm_min.py — 零依赖 AES-256-GCM 解密。

为什么不用 cryptography:
    PyInstaller frozen 环境下 `import cryptography` 会 ImportError，
    而随包已经有 libcrypto-3-x64.dll（应用根目录），直接 ctypes 调 EVP 最快。
兜底:
    再不行就走纯 Python AES + GHASH（慢但必然可用）。

接口:
    decrypt(key: bytes, blob: bytes) -> bytes
        blob = nonce(12) || ciphertext || tag(16)
"""
import ctypes
import ctypes.util
import os
import struct

# EVP 常量（OpenSSL 3.x，值稳定）
EVP_CTRL_GCM_SET_IVLEN = 0x9
EVP_CTRL_GCM_GET_TAG = 0x10
EVP_CTRL_GCM_SET_TAG = 0x11


# ---------------- OpenSSL / ctypes 后端 ----------------

_LIBCRYPTO = None


def _load_libcrypto():
    """按优先级找 libcrypto：随包 dll -> 系统 dll"""
    global _LIBCRYPTO
    if _LIBCRYPTO is not None:
        return _LIBCRYPTO

    cands = []

    # 1) 应用根目录（PyInstaller onedir：exe 同级的 libcrypto-3-x64.dll）
    try:
        import sys
        base = getattr(sys, "_MEIPASS", None)
        if base:
            cands.append(os.path.join(base, "libcrypto-3-x64.dll"))
            cands.append(os.path.join(os.path.dirname(base), "libcrypto-3-x64.dll"))
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        cands.append(os.path.join(exe_dir, "libcrypto-3-x64.dll"))
        cands.append(os.path.join(exe_dir, "_internal", "libcrypto-3-x64.dll"))
    except Exception:
        pass

    # 2) 本模块所在目录的上一级（_internal -> 应用根）
    here = os.path.dirname(os.path.abspath(__file__))
    cands.append(os.path.join(here, "..", "libcrypto-3-x64.dll"))
    cands.append(os.path.join(here, "libcrypto-3-x64.dll"))

    # 3) 系统
    for name in ("libcrypto-3-x64.dll", "libcrypto-3.dll", "libcrypto.dll"):
        cands.append(name)

    for c in cands:
        if not c:
            continue
        try:
            lib = ctypes.WinDLL(c)
            # 校验关键符号存在
            lib.EVP_aes_256_gcm.restype = ctypes.c_void_p
            lib.EVP_CIPHER_CTX_new.restype = ctypes.c_void_p
            _LIBCRYPTO = lib
            return lib
        except Exception:
            continue

    _LIBCRYPTO = False
    return False


def _decrypt_openssl(key, nonce, ct, tag):
    lib = _load_libcrypto()
    if not lib:
        raise RuntimeError("libcrypto 不可用")

    lib.EVP_CIPHER_CTX_new.restype = ctypes.c_void_p
    lib.EVP_CIPHER_CTX_new.argtypes = []
    lib.EVP_CIPHER_CTX_free.argtypes = [ctypes.c_void_p]

    lib.EVP_CIPHER_CTX_ctrl.restype = ctypes.c_int
    lib.EVP_CIPHER_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]

    lib.EVP_DecryptInit_ex.restype = ctypes.c_int
    lib.EVP_DecryptInit_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_void_p, ctypes.c_void_p]
    lib.EVP_DecryptUpdate.restype = ctypes.c_int
    lib.EVP_DecryptUpdate.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                                      ctypes.c_void_p, ctypes.c_int]
    lib.EVP_DecryptFinal_ex.restype = ctypes.c_int
    lib.EVP_DecryptFinal_ex.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]

    ctx = lib.EVP_CIPHER_CTX_new()
    if not ctx:
        raise RuntimeError("EVP_CIPHER_CTX_new 失败")
    try:
        cipher = lib.EVP_aes_256_gcm()

        if lib.EVP_DecryptInit_ex(ctx, ctypes.c_void_p(cipher), None, None, None) != 1:
            raise RuntimeError("DecryptInit_ex(cipher) 失败")
        if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, len(nonce), None) != 1:
            raise RuntimeError("SET_IVLEN 失败")
        if lib.EVP_DecryptInit_ex(ctx, None, None,
                                  ctypes.c_char_p(key), ctypes.c_char_p(nonce)) != 1:
            raise RuntimeError("DecryptInit_ex(key/iv) 失败")

        out = ctypes.create_string_buffer(len(ct) + 16)
        outl = ctypes.c_int(0)
        if lib.EVP_DecryptUpdate(ctx, out, ctypes.byref(outl),
                                 ctypes.c_char_p(ct), len(ct)) != 1:
            raise RuntimeError("DecryptUpdate 失败")
        total = outl.value

        tagbuf = ctypes.create_string_buffer(tag, len(tag))
        if lib.EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_TAG, len(tag), tagbuf) != 1:
            raise RuntimeError("SET_TAG 失败")

        fin = ctypes.c_int(0)
        if lib.EVP_DecryptFinal_ex(ctx, ctypes.byref(out, total), ctypes.byref(fin)) != 1:
            raise RuntimeError("GCM tag 校验失败")
        total += fin.value

        return out.raw[:total]
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)


# ---------------- 纯 Python 兜底（AES-256 + GHASH） ----------------

_SBOX = None


def _build_sbox():
    global _SBOX
    if _SBOX is not None:
        return _SBOX
    p = 1
    q = 1
    sbox = [0] * 256
    while True:
        # p 乘 3
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        # q 除 3
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) \
            ^ ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    _SBOX = sbox
    return sbox


def _xtime(a):
    a <<= 1
    if a & 0x100:
        a = (a ^ 0x1B) & 0xFF
    return a & 0xFF


def _mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


def _expand_key(key):
    """AES-256 密钥扩展 -> 60 个 32bit 字"""
    sbox = _build_sbox()
    nk = len(key) // 4          # 8
    nr = nk + 6                 # 14
    w = [int.from_bytes(key[4 * i:4 * i + 4], "big") for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = w[i - 1]
        if i % nk == 0:
            t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
            t = ((sbox[(t >> 24) & 0xFF] << 24) | (sbox[(t >> 16) & 0xFF] << 16) |
                 (sbox[(t >> 8) & 0xFF] << 8) | sbox[t & 0xFF])
            t ^= rcon << 24
            rcon = _xtime(rcon)
        elif i % nk == 4:
            t = ((sbox[(t >> 24) & 0xFF] << 24) | (sbox[(t >> 16) & 0xFF] << 16) |
                 (sbox[(t >> 8) & 0xFF] << 8) | sbox[t & 0xFF])
        w.append(w[i - nk] ^ t)
    return w, nr


def _encrypt_block(w, nr, block):
    sbox = _build_sbox()
    s = [list(block[i::4]) for i in range(4)]   # 4 列，每列 4 字节

    def add_round_key(rnd):
        for c in range(4):
            k = w[rnd * 4 + c]
            for r in range(4):
                s[c][r] ^= (k >> (24 - 8 * r)) & 0xFF

    add_round_key(0)
    for rnd in range(1, nr + 1):
        # SubBytes + ShiftRows
        for c in range(4):
            for r in range(4):
                s[c][r] = sbox[s[c][r]]
        s = [s[c][(r + c) % 4] for r in range(4)] if False else s  # 占位
        # ShiftRows: 行 r 左移 r
        ns = [[0] * 4 for _ in range(4)]
        for c in range(4):
            for r in range(4):
                ns[c][r] = s[(c + r) % 4][r]
        s = ns
        if rnd != nr:
            # MixColumns
            for c in range(4):
                a0, a1, a2, a3 = s[c]
                s[c] = [
                    _mul(a0, 2) ^ _mul(a1, 3) ^ a2 ^ a3,
                    a0 ^ _mul(a1, 2) ^ _mul(a2, 3) ^ a3,
                    a0 ^ a1 ^ _mul(a2, 2) ^ _mul(a3, 3),
                    _mul(a0, 3) ^ a1 ^ a2 ^ _mul(a3, 2),
                ]
        add_round_key(rnd)

    out = bytearray(16)
    for c in range(4):
        for r in range(4):
            out[4 * c + r] = s[c][r]
    return bytes(out)


def _inc32(b):
    n = (b[-4] << 24) | (b[-3] << 16) | (b[-2] << 8) | b[-1]
    n = (n + 1) & 0xFFFFFFFF
    return b[:-4] + n.to_bytes(4, "big")


def _ghash(h, data):
    """GHASH（仅 16 字节对齐数据）"""
    y = 0
    Hi = int.from_bytes(h, "big")
    for i in range(0, len(data), 16):
        y ^= int.from_bytes(data[i:i + 16], "big")
        # GF(2^128) 乘法
        z = 0
        v = y
        for bit in range(127, -1, -1):
            if (Hi >> bit) & 1:
                z ^= v
            if v & 1:
                v = (v >> 1) ^ (0xE1 << 120)
            else:
                v >>= 1
        y = z
    return y.to_bytes(16, "big")


def _decrypt_pure(key, nonce, ct, tag):
    w, nr = _expand_key(key)
    # H = AES_K(0^128)
    h = _encrypt_block(w, nr, b"\x00" * 16)
    # J0 = nonce || 0x00000001
    j0 = nonce + b"\x00\x00\x00\x01"
    # CTR 解密
    out = bytearray()
    ctr = j0
    for i in range(0, len(ct), 16):
        ctr = _inc32(ctr)
        ks = _encrypt_block(w, nr, ctr)
        chunk = ct[i:i + 16]
        out.extend(bytes(a ^ b for a, b in zip(chunk, ks)))
    # tag 校验：S = GHASH(A || C || len)
    auth = _ghash(h, ct + b"\x00" * ((16 - len(ct) % 16) % 16)
                  + struct.pack(">QQ", 0, len(ct) * 8))
    expect = bytes(a ^ b for a, b in zip(auth, _encrypt_block(w, nr, j0)))
    if expect != tag:
        raise RuntimeError("GCM tag 校验失败")
    return bytes(out)


# ---------------- 对外接口 ----------------

def decrypt(key, blob):
    if len(blob) < 28:
        raise RuntimeError("密文过短")
    nonce, ct, tag = blob[:12], blob[12:-16], blob[-16:]
    try:
        return _decrypt_openssl(key, nonce, ct, tag)
    except Exception as e1:
        try:
            return _decrypt_pure(key, nonce, ct, tag)
        except Exception as e2:
            raise RuntimeError("AES-GCM 解密失败: openssl=%r pure=%r" % (e1, e2))


if __name__ == "__main__":
    import hashlib
    import sys
    import time

    RAW = "ac75a2cfdc1c6e90155a48cc46dfd4daaa42c031a426201e2ad2c83eff943b87"
    key = hashlib.sha256(bytes.fromhex(RAW)).digest()

    sentinel = bytes.fromhex(
        "777d54761a1e3d0ac45463ff23b31affe0092f59dc1f946e92853c3d8203a858"
        "1082cd376d7ec9f4a7ed69ac27ed4949e9")
    print("sentinel:", decrypt(key, sentinel))

    if len(sys.argv) > 1:
        t = time.time()
        blob = open(sys.argv[1], "rb").read()
        pt = decrypt(key, blob)
        print("model:", len(pt), "in %.2fs" % (time.time() - t), pt[:24])
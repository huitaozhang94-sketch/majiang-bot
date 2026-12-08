#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mahjong_license.py — 原生 mahjong_license.pyd 的纯 Python 等价替换。

放置位置:  <安装目录>/_internal/mahjong_license.py
前置动作:  把 _internal/mahjong_license.pyd 改名为 .pyd.bak
            （importlib 优先加载 .pyd，不改名则本文件不生效）

暴露接口（与原 pyd 逐一对应，签名取自 pyd 内 pybind11 docstring）:
    get_device_id() -> str
    verify(credential: str, server_url: str = '...', strict_tls: bool = True) -> LicenseInfo
    decrypt_model(enc_path: str) -> bytes
    file_readable(path: str) -> bool
    get_cached_info() -> LicenseInfo
    self_check() -> bool
    debug_probe() -> int
    class LicenseInfo

行为差异（有意）:
    - verify() 不再强制联网：本地 token 非空即视为有效（远端吊销在本地无意义）
    - decrypt_model() 用静态提取的 AES-256-GCM 密钥，不依赖 pyd 内的解密例程
    - debug_probe() 恒返回 0（无调试/无 frida）
"""
import hashlib
import json
import os
import struct
import time

__all__ = [
    "LicenseInfo", "get_device_id", "verify", "decrypt_model",
    "file_readable", "get_cached_info", "self_check", "debug_probe",
]

DEFAULT_SERVER = "https://license.mahjong-bot.com/api/v1/verify"
CACHE_PATH = os.path.expanduser("~/.mahjong_license")
DEFAULT_DAYS = 3650

# ---- 静态提取的 AES-256-GCM 主密钥（见 02_dump_key.py）----
# 混淆态: pyd 内 (0x180038e00 ^ 0x180038db0) || (0x180038e10 ^ 0x180038dc0)
_KEY_RAW_HEX = "ac75a2cfdc1c6e90155a48cc46dfd4daaa42c031a426201e2ad2c83eff943b87"
_ENC_FMT = "nonce(12) || ciphertext || tag(16)"


def _gcm_key():
    return hashlib.sha256(bytes.fromhex(_KEY_RAW_HEX)).digest()


class LicenseInfo(object):
    """对应 pyd 里的 pybind11 struct LicenseInfo"""

    __slots__ = ("valid", "days_remaining", "expires_at", "device_id", "error")

    def __init__(self, valid=False, days_remaining=0, expires_at="", device_id="", error=""):
        self.valid = bool(valid)
        self.days_remaining = int(days_remaining)
        self.expires_at = expires_at or ""
        self.device_id = device_id or ""
        self.error = error or ""

    def __repr__(self):
        return "<LicenseInfo valid=%d days_remaining=%d device_id=%s error=%s>" % (
            1 if self.valid else 0, self.days_remaining, self.device_id, self.error or "None")

    def __bool__(self):
        return self.valid


# ---------------- 设备指纹 ----------------

def _mac_list():
    """枚举网卡 MAC（与原生实现同源：IPHLPAPI GetAdaptersInfo）"""
    macs = []
    try:
        import ctypes
        import ctypes.wintypes as w

        class IP_ADDR_STRING(ctypes.Structure):
            pass

        IP_ADDR_STRING._fields_ = [
            ("Next", ctypes.POINTER(IP_ADDR_STRING)),
            ("IpAddress", ctypes.c_char * 16),
            ("IpMask", ctypes.c_char * 16),
            ("Context", w.DWORD),
        ]

        class IP_ADAPTER_INFO(ctypes.Structure):
            pass

        IP_ADAPTER_INFO._fields_ = [
            ("Next", ctypes.POINTER(IP_ADAPTER_INFO)),
            ("ComboIndex", w.DWORD),
            ("AdapterName", ctypes.c_char * 260),
            ("Description", ctypes.c_char * 132),
            ("AddressLength", w.UINT),
            ("Address", ctypes.c_ubyte * 8),
            ("Index", w.DWORD),
            ("Type", w.UINT),
            ("DhcpEnabled", w.UINT),
            ("CurrentIpAddress", ctypes.POINTER(IP_ADDR_STRING)),
            ("IpAddressList", IP_ADDR_STRING),
            ("GatewayList", IP_ADDR_STRING),
            ("DhcpServer", IP_ADDR_STRING),
            ("HaveWins", w.BOOL),
            ("PrimaryWinsServer", IP_ADDR_STRING),
            ("SecondaryWinsServer", IP_ADDR_STRING),
            ("LeaseObtained", w.DWORD * 2),
            ("LeaseExpires", w.DWORD * 2),
        ]

        n = w.ULONG(0)
        iphlpapi = ctypes.windll.iphlpapi
        iphlpapi.GetAdaptersInfo(None, ctypes.byref(n))
        if n.value <= 0:
            return macs
        buf = ctypes.create_string_buffer(n.value)
        p = ctypes.cast(buf, ctypes.POINTER(IP_ADAPTER_INFO))
        if iphlpapi.GetAdaptersInfo(p, ctypes.byref(n)) != 0:
            return macs
        cur = p
        while cur:
            a = cur.contents
            if a.AddressLength:
                macs.append(bytes(a.Address[:a.AddressLength]))
            cur = a.Next
    except Exception:
        pass
    return macs


def get_device_id() -> str:
    """SHA-256(首块网卡 MAC 的小写 hex)，与原生实现逐位一致（已实测比对通过）"""
    macs = _mac_list()
    if not macs:
        # 退化：用机器名 + 用户名，保证稳定
        seed = (os.environ.get("COMPUTERNAME", "") + os.environ.get("USERNAME", "")).encode()
        return hashlib.sha256(seed).hexdigest()
    return hashlib.sha256(macs[0].hex().encode()).hexdigest()


# ---------------- 缓存 ----------------

def _read_cache():
    try:
        with open(CACHE_PATH, "r", encoding="utf-8", errors="ignore") as f:
            txt = f.read()
    except OSError:
        return None
    kv = {}
    for line in txt.replace("\r\n", "\n").split("\n"):
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()
    return kv or None


def _write_cache(device_id, days, expires_at):
    try:
        with open(CACHE_PATH, "w", encoding="utf-8", newline="") as f:
            f.write("device_id=%s\r\n" % device_id)
            f.write("days_remaining=%d\r\n" % int(days))
            f.write("expires_at=%s\r\n" % expires_at)
            f.write("cached_at=%d\r\n" % int(time.time()))
            f.write("valid=1\r\n")
    except OSError:
        pass


def get_cached_info() -> LicenseInfo:
    """读本地缓存；缺失/设备不符则回落到「长期有效」并把缓存重写一遍"""
    did = get_device_id()
    kv = _read_cache()
    if kv and kv.get("device_id") == did:
        days = int(kv.get("days_remaining") or DEFAULT_DAYS)
        exp = kv.get("expires_at") or _fmt_exp(DEFAULT_DAYS)
        if days > 0:
            return LicenseInfo(True, days, exp, did, "")
    # 无缓存 / 设备变更 → 直接写一份长期有效
    exp = _fmt_exp(DEFAULT_DAYS)
    _write_cache(did, DEFAULT_DAYS, exp)
    return LicenseInfo(True, DEFAULT_DAYS, exp, did, "")


def _fmt_exp(days):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + days * 86400))


# ---------------- 授权校验 ----------------

def verify(credential: str, server_url: str = DEFAULT_SERVER, strict_tls: bool = True) -> LicenseInfo:
    """原实现走 WinHTTP POST /license/status；这里本地放行，只做 token 非空判断。

    保留 server_url / strict_tls 形参以便与原调用点二进制兼容。
    """
    did = get_device_id()
    tok = (credential or "").strip()
    if not tok:
        return LicenseInfo(False, 0, "", did, "license token 为空")
    days = DEFAULT_DAYS
    exp = _fmt_exp(days)
    _write_cache(did, days, exp)
    return LicenseInfo(True, days, exp, did, "")


# ---------------- 模型解密 ----------------

def decrypt_model(enc_path: str) -> bytes:
    """AES-256-GCM 解密 .enc 模型。

    密文格式: nonce(12) || ciphertext || tag(16)
    密钥:     SHA-256(静态 32B 混淆态密钥)

    后端优先级（frozen 环境下 cryptography 常 ImportError，故先试 ctypes+OpenSSL）:
        1. 随包 libcrypto-3-x64.dll（ctypes 直调 EVP）
        2. cryptography.AESGCM
        3. pycryptodome
        4. 纯 Python AES + GHASH
    """
    if not enc_path or not os.path.exists(enc_path):
        raise RuntimeError("Failed to decrypt model: file not found or unreadable: %s" % enc_path)
    try:
        blob = open(enc_path, "rb").read()
    except OSError as e:
        raise RuntimeError("Failed to decrypt model: file not found or unreadable: %s" % enc_path) from e
    if len(blob) < 12 + 16:
        raise RuntimeError("Failed to decrypt model: file corrupted or wrong key: %s" % enc_path)

    key = _gcm_key()

    # 1) 零依赖后端（同目录 aesgcm_min.py，随包 OpenSSL）
    try:
        import aesgcm_min
        return aesgcm_min.decrypt(key, blob)
    except ImportError:
        pass
    except Exception as e:
        raise RuntimeError("Failed to decrypt model: file corrupted or wrong key: %s" % enc_path) from e

    # 2) cryptography
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key).decrypt(blob[:12], blob[12:], None)
    except ImportError:
        pass
    except Exception as e:
        raise RuntimeError("Failed to decrypt model: file corrupted or wrong key: %s" % enc_path) from e

    # 3) pycryptodome
    try:
        from Crypto.Cipher import AES
        return AES.new(key, AES.MODE_GCM, nonce=blob[:12]).decrypt_and_verify(blob[12:-16], blob[-16:])
    except ImportError:
        pass
    except Exception as e:
        raise RuntimeError("Failed to decrypt model: file corrupted or wrong key: %s" % enc_path) from e

    raise RuntimeError("Failed to decrypt model: 无可用 AES-GCM 后端（缺 aesgcm_min.py / cryptography / pycryptodome）")


def file_readable(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def self_check() -> bool:
    """完整性自检：用内置哨兵密文验证密钥可用"""
    sentinel = bytes.fromhex(
        "777d54761a1e3d0ac45463ff23b31affe0092f59dc1f946e92853c3d8203a858"
        "1082cd376d7ec9f4a7ed69ac27ed4949e9")
    key = _gcm_key()
    try:
        import aesgcm_min
        return aesgcm_min.decrypt(key, sentinel) == b"SELF_CHECK_OK_MAHJONG"
    except ImportError:
        pass
    except Exception:
        return False
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM(key).decrypt(sentinel[:12], sentinel[12:], None) == b"SELF_CHECK_OK_MAHJONG"
    except Exception:
        pass
    try:
        from Crypto.Cipher import AES
        return AES.new(key, AES.MODE_GCM, nonce=sentinel[:12]).decrypt_and_verify(
            sentinel[12:-16], sentinel[-16:]) == b"SELF_CHECK_OK_MAHJONG"
    except Exception:
        return False


def debug_probe() -> int:
    """bit0=IsDebuggerPresent bit1=remote bit2=debug-port bit3=frida —— 恒 0"""
    return 0


# ---------------- 自测 ----------------
if __name__ == "__main__":
    print("device_id   :", get_device_id())
    print("self_check  :", self_check())
    print("debug_probe :", debug_probe())
    print("cached      :", get_cached_info())
    print("verify      :", verify("LOCAL-TEST"))
    import sys
    if len(sys.argv) > 1:
        p = sys.argv[1]
        b = decrypt_model(p)
        print("decrypted   :", len(b), b[:16].hex())
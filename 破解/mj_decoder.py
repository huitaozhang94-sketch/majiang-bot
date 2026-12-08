#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
mj_decoder.py — 独立帧解码器（绕开 decoder.pyd 的版本限制）

问题
----
decoder.pyd 内部常量表只认特定 flue 版本：
    hook_offset(26503) -> 0x5d58d50   有
    hook_offset(26134) -> KeyError    微信 4.0 的 flue，作者没适配
改 pyd 里的字符串会触发 decoder.constants_guard 完整性校验 → 崩溃。
在 hook_offsets.json 里加 26134 也没用，因为 pyd 不走那个 json，
它走自己编译进去的常量表。

做法
----
完全绕开 pyd 的常量表，直接复用 pyd 里已经写好的两样东西：

    1. WmpfVersionConfig.make_frida_code()
       —— 生成完整 frida JS（异常监视 + VQ 守卫 + 帧过滤 + 统计），
          这套 JS 已经在 26503 上跑通，逻辑是通用的。

    2. LiveDecoder.on_frida_message(msg, data)
       —— 接收 frida 发来的数据，内部解析成手牌/副露/牌河/座位等。

自己补上 pyd 缺的那一环：**把 26134 的 flue 偏移填对**。

偏移怎么来
----------
0x5d58d50 在 26134 里对应 prologue + 0x30 的位置，实测 90 秒 0 命中，
说明这个值对 26134 无效。真正需要的是 26134 自己的帧函数。

本脚本支持三种偏移来源：
    --offset 0x...        直接指定
    --auto                自动扫描（见 find_offset()）
    （默认）              从工作区 cache 文件读取，没有则报错并提示

抓到的帧也落盘，方便离线复查。

用法
----
    # 1) 先试已知偏移（可能不行，看命中率）
    python mj_decoder.py run --version 26134 --offset 0x5d58d50 --seconds 120

    # 2) 自动找偏移
    python mj_decoder.py find --version 26134

    # 3) 找到后跑
    python mj_decoder.py run --version 26134 --offset 0x<找到的> --seconds 300

    # 4) 只解析已抓的帧
    python mj_decoder.py parse --dir frames/
"""
import argparse
import json
import os
import struct
import sys
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.join(os.path.dirname(HERE), "解包", "WeileMahjongBot")
INTERNAL = os.path.join(BOT, "_internal")
FRAMES_DIR = os.path.join(HERE, "frames")
CACHE = os.path.join(HERE, "offset_cache.json")

if INTERNAL not in sys.path:
    sys.path.insert(0, INTERNAL)


# ---------------- 依赖检查 ----------------

def _load_codec():
    """加载 pyd 里现成的 WmpfVersionConfig 和 LiveDecoder。"""
    from decoder.live_decoder import WmpfVersionConfig, LiveDecoder, make_decoder
    from decoder import constants_guard as G
    return WmpfVersionConfig, LiveDecoder, make_decoder, G


def _load_frida():
    import frida
    return frida


# ---------------- 偏移缓存 ----------------

def load_cache():
    if not os.path.exists(CACHE):
        return {}
    try:
        return json.load(open(CACHE, encoding="utf-8"))
    except Exception:
        return {}


def save_cache(d):
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def get_offset(version):
    return load_cache().get(str(version))


def put_offset(version, offset, abi="framev1", hdr="sess0", note=""):
    d = load_cache()
    d[str(version)] = {"offset": hex(offset), "abi": abi,
                       "hdr_check": hdr, "note": note,
                       "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
    save_cache(d)


# ---------------- 进程选择 ----------------

def pick_pid(frida_mod, wanted=0):
    if wanted:
        return wanted
    dev = frida_mod.get_local_device()
    cands = [p.pid for p in dev.enumerate_processes()
             if p.name.lower() == "wechatappex.exe"]
    if not cands:
        return None

    import subprocess
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='WeChatAppEx.exe'\" | "
          "ForEach-Object { $c=$_.CommandLine; $t='main'; "
          "if($c -match '--utility-sub-type=([\\w.\\-]+)'){$t=$matches[1]}; "
          "Write-Output ('{0}|{1}' -f $_.ProcessId,$t) }")
    info = {}
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, text=True, timeout=15,
                           encoding="utf-8", errors="replace")
        for line in (r.stdout or "").strip().splitlines():
            if "|" in line:
                a, b = line.split("|", 1)
                if a.strip().isdigit():
                    info[int(a.strip())] = b.strip()
    except Exception:
        pass

    # 优先级：NetworkService > ILinkServiceHost > main > 任意
    for want in ("network.mojom.NetworkService",
                 "flue.mojom.ILinkServiceHost", "main"):
        for pid in cands:
            if info.get(pid) == want:
                return pid
    return cands[0]


def find_flue_version(frida_mod, pid):
    """读 flue.dll 的文件版本，返回版本键（第4段）。"""
    import subprocess
    ps = ("$p=Get-Process -Id %d -ErrorAction SilentlyContinue; "
          "if($p){ $m=$p.Modules | Where-Object {$_.ModuleName -like 'flue*'}; "
          "if($m){ Write-Output $m.FileVersionInfo.FileVersion } }" % pid)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, text=True, timeout=15,
                           encoding="utf-8", errors="replace")
        v = (r.stdout or "").strip().splitlines()
        if v:
            parts = v[0].strip().split(".")
            if len(parts) >= 4:
                return int(parts[3]), v[0].strip()
    except Exception:
        pass
    return None, None


# ---------------- 主流程 ----------------

def cmd_run(args):
    frida = _load_frida()
    VC, LiveDecoder, make_decoder, G = _load_codec()

    pid = pick_pid(frida, args.pid)
    if not pid:
        print("[X] 没有 WeChatAppEx 进程。先打开微信并进游戏。")
        return 1

    ver, verstr = find_flue_version(frida, pid)
    print("[*] PID %d   flue 版本: %s" % (pid, verstr or "?"))
    if ver and args.version and ver != args.version:
        print("[!] 命令行指定版本 %d，实际 %d，以实际为准" % (args.version, ver))
    if ver:
        args.version = ver

    # 偏移解析顺序：--offset > cache
    off = None
    if args.offset:
        off = int(args.offset, 16) if isinstance(args.offset, str) else args.offset
    else:
        c = get_offset(args.version)
        if c:
            off = int(c["offset"], 16)
            print("[*] 从 cache 读偏移: %s" % c["offset"])
    if off is None:
        print("[X] 没有 %d 的偏移。" % args.version)
        print("    先用 find 子命令自动找：")
        print("    python mj_decoder.py find --version %d" % args.version)
        return 1

    print("[*] 使用偏移 0x%x  abi=framev1  hdr=sess0  frame_arg=%d"
          % (off, args.frame_arg))

    # 构造配置并生成 JS
    known = frozenset()
    try:
        known = frozenset(G.js_known_wmsgs(args.version))
    except Exception:
        # 26134 没有白名单，用 game_wmsgs
        try:
            known = frozenset(G.game_wmsgs())
        except Exception:
            pass
    print("[*] wmsg 白名单 %d 个" % len(known))

    cfg = VC(version=args.version, hook_offset=off, abi="framev1",
             hdr_check="sess0", frame_arg=args.frame_arg,
             js_known_wmsgs=known)
    js = cfg.make_frida_code()
    print("[*] frida JS %d 字节" % len(js))

    # 起 decoder
    dec = make_decoder(seat=args.seat, ruleset="sichuan", version_config=cfg)
    print("[*] LiveDecoder 就绪")

    os.makedirs(args.out, exist_ok=True)

    dev = frida.get_local_device()
    session = dev.attach(pid)
    script = session.create_script(js)

    stat = {"frida": 0, "frames": 0, "big": 0, "unk": 0,
            "wmsg": Counter(), "t0": time.time()}

    def on_message(msg, data):
        # 交给 pyd 自己的处理器
        try:
            dec.on_frida_message(msg, data)
        except Exception as e:
            if args.verbose:
                print("  [dec err] %r" % (e,), flush=True)
            return

        p = msg.get("payload") if msg.get("type") == "send" else None
        if not p:
            return
        t = p.get("type")
        if t == "data":
            stat["frames"] += 1
            w = p.get("wmsg", 0)
            stat["wmsg"][w] += 1
            if args.verbose and stat["frames"] <= 40:
                print("  RX wmsg=%-6d len=%-6d seq=%s" % (
                    w, p.get("len", 0), p.get("seq", "?")), flush=True)
            # 落盘
            if args.save and data:
                fn = "%06d_w%d_%d.bin" % (stat["frames"], w, p.get("len", 0))
                try:
                    with open(os.path.join(args.out, fn), "wb") as f:
                        f.write(data)
                except OSError:
                    pass
            # 每隔一段打印状态
            if stat["frames"] % args.report == 0:
                _print_state(dec, stat)
        elif t == "ready":
            print("  [frida] ready flue=%s" % p.get("flue"), flush=True)
        elif t == "info":
            print("  [frida] %s" % p.get("msg"), flush=True)
        elif t == "error":
            print("  [frida ERR] %s" % p.get("msg"), flush=True)
        elif t == "stat":
            stat["big"] = p.get("max_len", 0)
            if args.verbose:
                print("  [frida stat] passed=%s max_len=%s" % (
                    p.get("passed"), p.get("max_len")), flush=True)

    def _print_state(dec, stat):
        try:
            hand = dec.get_hand_tiles() or []
            seat = dec.get_our_seat()
            phase = dec.get_phase()
            dq = dec.get_dingque_color(seat) if seat is not None else None
            melds = dec.get_melds() or {}
            print("  --- 帧=%d 手牌=%d张 座=%s 阶段=%s 定缺=%s 副露=%d ---" % (
                stat["frames"], len(hand), seat, phase, dq,
                sum(len(v) for v in melds.values())), flush=True)
            if hand:
                TILE = {0: "万", 1: "条", 2: "筒"}
                try:
                    txt = " ".join("%d%s" % (c & 15, TILE.get(c >> 4, "?"))
                                   for c in hand[:14])
                    print("      手牌: %s" % txt, flush=True)
                except Exception:
                    pass
        except Exception:
            pass

    script.on("message", on_message)
    script.load()

    print("[*] 跑 %d 秒。进牌桌打牌。" % args.seconds)
    try:
        for i in range(args.seconds):
            time.sleep(1)
            if (i + 1) % 15 == 0:
                print("  ...%ds 帧=%d" % (i + 1, stat["frames"]), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            session.detach()
        except Exception:
            pass

    print("\n[*] 结束。总帧 %d" % stat["frames"])
    if stat["wmsg"]:
        print("wmsg 分布:")
        for w, n in stat["wmsg"].most_common(20):
            print("  %-8d %5d" % (w, n))
    else:
        print("[!] 一帧都没抓到。偏移可能不对，试 find 子命令。")

    _print_state(dec, stat)

    meta = os.path.join(args.out, "meta.json")
    with open(meta, "w", encoding="utf-8") as f:
        json.dump({
            "pid": pid, "version": args.version, "offset": hex(off),
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "frames": stat["frames"],
            "wmsg": dict(stat["wmsg"]),
        }, f, ensure_ascii=False, indent=2)
    print("[*] 清单: %s" % meta)
    return 0 if stat["frames"] else 2


# ---------------- 自动找偏移 ----------------

PROBE_JS = r"""
var flue = Process.findModuleByName("flue.dll");
if (!flue) { send({t:"noflue"}); }
else {
  var base = flue.base;
  // 候选偏移：由 Python 侧通过 rpc 传入
  rpc.exports = {
    probe: function(offsets) {
      var out = [];
      offsets.forEach(function(o){
        var a = base.add(o);
        var h = "";
        try { for (var i=0;i<16;i++) h += ("0"+a.add(i).readU8().toString(16)).slice(-2); } catch(e){ h="ERR"; }
        out.push({off:o, hex:h});
      });
      return out;
    }
  };
  send({t:"ready", base: base.toString()});
}
"""


def cmd_find(args):
    """自动扫候选偏移：在原 0x5d58d50 附近 ±0x400 范围找函数入口。"""
    frida = _load_frida()
    VC, LiveDecoder, make_decoder, G = _load_codec()

    pid = pick_pid(frida, args.pid)
    if not pid:
        print("[X] 没有 WeChatAppEx 进程")
        return 1
    ver, verstr = find_flue_version(frida, pid)
    print("[*] PID %d flue %s" % (pid, verstr or "?"))

    dev = frida.get_local_device()
    session = dev.attach(pid)
    script = session.create_script(PROBE_JS)
    ready = []
    script.on("message", lambda m, d: ready.append(m))
    script.load()
    for _ in range(10):
        time.sleep(0.5)
        if ready:
            break

    # 基准偏移：优先用已有版本
    base_off = args.base or None
    if not base_off:
        for v in (26503, 26502, 26073, 25715):
            try:
                base_off = G.hook_offset(v)
                print("[*] 参考 %d 的偏移 0x%x" % (v, base_off))
                break
            except Exception:
                continue
    if not base_off:
        print("[X] 没有参考偏移，用 --base 指定")
        return 1

    # 在 ±0x800 内以 0x10 步长扫
    cands = list(range(base_off - 0x800, base_off + 0x800, 0x10))
    print("[*] 扫 %d 个候选点" % len(cands))

    res = script.exports_sync.probe(cands)
    # 找函数入口特征：56 57 / 48 89 5C 24 / 40 55 / 48 83 EC
    PROLOGUES = ["5657", "48895c24", "4055", "4883ec", "41574156", "4157415", "4881ec"]
    hits = []
    for r in res:
        h = r["hex"]
        if h == "ERR":
            continue
        if any(h.startswith(p) for p in PROLOGUES):
            hits.append((r["off"], h))

    print("\n函数入口候选:")
    for off, h in hits[:30]:
        print("  0x%-10x  %s" % (off, h))

    try:
        session.detach()
    except Exception:
        pass

    if not hits:
        print("\n[X] 附近没找到函数入口。需要扩大到 --base 范围。")
        return 2

    print("\n[*] 下一步：用 run --offset 0x<候选> 逐个试，看哪个能抓到帧")
    return 0


# ---------------- 纯解析 ----------------

def cmd_parse(args):
    """解析已抓的帧（用 LiveDecoder）。"""
    from ssl_capture import make_sink
    files = sorted(f for f in os.listdir(args.dir) if f.endswith(".bin"))
    if args.limit:
        files = files[:args.limit]
    print("解析 %d 个文件" % len(files))

    sink = make_sink(0)
    dec = sink.decoder
    errors = 0
    for fn in files:
        p = os.path.join(args.dir, fn)
        with open(p, "rb") as source:
            raw = source.read()
        if len(raw) < 4:
            continue
        flen, wmsg = struct.unpack_from("<HH", raw, 0)
        if flen != len(raw) or len(raw) < 8 or raw[7] not in (8, 24):
            print("    跳过非完整协议帧: %s" % fn)
            errors += 1
            continue
        print("\n%-40s wmsg=%-6d len=%-6d" % (fn, wmsg, flen))
        print("    %s" % raw[4:48].hex(" "))
        try:
            if "_tx_" in fn:
                direction = "tx"
            elif "_rx_" in fn:
                direction = "rx"
            else:
                direction = "tx" if raw[5] & 0x80 else "rx"
            sink.feed({"raw": raw, "wmsg": wmsg, "len": flen, "direction": direction})
            hand = dec.get_hand_tiles() or []
            if hand:
                TILE = {0: "万", 1: "条", 2: "筒"}
                print("    手牌 %d 张: %s" % (len(hand), " ".join(
                    "%d%s" % (c & 15, TILE.get(c >> 4, "?")) for c in hand)))
        except Exception as e:
            print("    解析失败: %r" % (e,))
            errors += 1
    return 1 if errors else 0


def main():
    ap = argparse.ArgumentParser(description="微乐麻将独立帧解码器")
    sub = ap.add_subparsers(dest="cmd")

    r = sub.add_parser("run", help="抓帧并解析")
    r.add_argument("--pid", type=int, default=0)
    r.add_argument("--version", type=int, default=0, help="flue 版本（默认自动探测）")
    r.add_argument("--offset", default=None, help="hook 偏移，如 0x5d58d50")
    r.add_argument("--frame-arg", type=int, default=1)
    r.add_argument("--seat", type=int, default=None, choices=range(4))
    r.add_argument("--seconds", type=int, default=180)
    r.add_argument("--out", default=FRAMES_DIR)
    r.add_argument("--save", action="store_true", default=True)
    r.add_argument("--report", type=int, default=200, help="每N帧打印状态")
    r.add_argument("--verbose", action="store_true")
    r.set_defaults(func=cmd_run)

    f = sub.add_parser("find", help="自动扫偏移")
    f.add_argument("--pid", type=int, default=0)
    f.add_argument("--base", default=None, help="基准偏移 0x...")
    f.set_defaults(func=cmd_find)

    p = sub.add_parser("parse", help="解析已抓帧")
    p.add_argument("--dir", required=True)
    p.add_argument("--limit", type=int, default=0)
    p.set_defaults(func=cmd_parse)

    args = ap.parse_args()
    if not args.cmd:
        ap.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

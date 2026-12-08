#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ssl_capture.py — 微信 flue 26134 的 TLS/WebSocket 游戏帧适配。

已实机验证（2026-11-16）：
  SSL_write RVA 0x595170，SSL_read RVA 0x4efb3f0。
  二者参数为 SSL*、直接缓冲区指针、长度。0x45cd70 是 recv 包装层。
  挂钩前检查 flue 的 SizeOfImage 和入口字节，拒绝不匹配版本。

链路：TLS 明文 → 按 SSL*/方向分流 → WebSocket 去遮罩/重组 → 完整游戏帧
      → make_decoder(ruleset='sichuan') → 可选本机诊断建议。

用法：
  python ssl_capture.py --seconds 180 --decode
  python ssl_capture.py --pid 17396 --seconds 180 --decode --out frames/new_run
  python ssl_capture.py --replay diagnostics/ssl26134_live_20261116_154711.jsonl --decode
  python ssl_capture.py --replay <TLS记录.jsonl> --decide --out frames/replay

--decide 会把完整本家回合状态提交到本机 8100，只保存建议，不执行点击。
--strict 会丢弃白名单以外的房间消息，完整解码时请保留默认值。
"""
import argparse
import json
import os
import struct
import sys
import time
import urllib.request
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.join(os.path.dirname(HERE), "解包", "WeileMahjongBot")
INTERNAL = os.path.join(BOT, "_internal")
OUTDIR = os.path.join(HERE, "frames")

if INTERNAL not in sys.path:
    sys.path.insert(0, INTERNAL)

# ---- SSL 函数 RVA ----
# 26134 (flue 2.5.8.26134, 227MB)
SSL_RVA_26134 = {
    "SSL_write": 0x595170,
    "SSL_read": 0x4EFB3F0,
}
SSL_SIGNATURES_26134 = {
    "SSL_write": "415741564154565755534883ec504489",
    "SSL_read": "4157415641554154565755534881ec38",
}
IMAGE_SIZE_26134 = 0xE708000

# 26318: located independently via SSL_read/SSL_write string references and
# PE unwind boundaries in flue 2.5.9.26318. Never reuse a different image's RVA.
TLS_PROFILES = {
    IMAGE_SIZE_26134: {"version": 26134, "rvas": SSL_RVA_26134},
    0xE7DD000: {"version": 26318, "rvas": {
        "SSL_write": 0x598270, "SSL_read": 0x4FB4280}},
}

# 微信 4.2 新 flue (178MB, 有 .gxfg/.retplne 段)
SSL_RVA_V2 = {
    "SSL_write": 0x68C57F0,
    "SSL_read":  0x68C5AF0,
}

# ---- 从 decoder 解出的 wmsg 白名单 ----
KNOWN_WMSGS = frozenset([
    16, 17, 18, 19, 21, 22, 25, 28, 29, 30, 32, 33, 34, 35, 36, 37, 38, 39, 40,
    53, 57, 59, 60, 100, 101, 102, 103, 104, 105, 106, 200, 201, 202, 203, 205,
    208, 300, 501, 502, 503, 504, 506, 507, 508, 511, 512, 513, 514, 550,
    1001, 1002, 1004, 1006, 1007, 1010, 4128, 4129,
])

WMSG_HINT = {
    16: "DeskInfo", 17: "EnterRoom", 18: "GameStart", 19: "Deal",
    21: "DingQue", 22: "HuanSanZhang", 25: "OutCard", 28: "Peng",
    29: "Gang", 30: "Hu", 32: "Pass", 33: "Chi", 34: "ActionResult",
}


# ---------------- frida 脚本模板 ----------------

CAPTURE_JS = r"""
var MODNAME = "__MOD__";
var flue = Process.findModuleByName(MODNAME);
var profiles = __PROFILES__;
var profile = flue ? profiles[String(flue.size)] : null;
if (!flue) {
  send({t:"fatal", msg:"no " + MODNAME});
} else if (!profile) {
  send({t:"fatal", msg:"unsupported flue image size: " + flue.size});
} else {
  var base = flue.base;
  send({t:"base", v: base.toString(), size: flue.size, version: profile.version});

  var FNS = profile.fns;
  var okCount = 0;

  FNS.forEach(function(f){
    var addr = base.add(f.rva);
    try {
      var signature = Array.from(new Uint8Array(addr.readByteArray(f.sig.length / 2)))
        .map(function(b){return ("0" + b.toString(16)).slice(-2);}).join("");
      if (signature !== f.sig) throw new Error("entry signature mismatch");
      Interceptor.attach(addr, {
        onEnter: function(args) {
          this.fn = f.name;
          this.ssl = args[0].toString();
          this.buf = args[1];
          this.cap = args[2].toInt32();
          this.copy = null;
          if (this.cap <= 0 || this.cap > 1048576) return;
          if (f.name === "SSL_write") {
            try { this.copy = this.buf.readByteArray(this.cap); } catch(e) {}
          }
        },
        onLeave: function(ret) {
          var r = ret.toInt32();
          if (r <= 0 || r > this.cap || this.cap > 1048576) return;
          if (f.name === "SSL_write" && this.copy === null) return;
          try {
            var bytes = this.copy ? this.copy.slice(0, r) : this.buf.readByteArray(r);
            send({t:"data", fn: this.fn, ssl: this.ssl, n: r}, bytes);
          } catch(e) { send({t:"err", n:this.fn, e:String(e)}); }
        }
      });
      okCount++;
      send({t:"hook", n: f.name, at: addr.toString()});
    } catch(e) {
      send({t:"err", n: f.name, e: String(e.message || e)});
    }
  });
  send({t:"ready", hooked: okCount, total: FNS.length, version: profile.version});
}
"""

PROBE_JS = r"""
var MODNAME = "__MOD__";
var flue = Process.findModuleByName(MODNAME);
if (!flue) { send({t:"fatal"}); }
else {
  var base = flue.base;
  send({t:"baseinfo", base: base.toString(), size: flue.size});
  var peOff = base.add(0x3c).readU32();
  var pe = base.add(peOff);
  var nsec = pe.add(6).readU16();
  var optsz = pe.add(20).readU16();
  var so = pe.add(24 + optsz);
  var S = {};
  for (var i=0;i<nsec;i++){
    var s = so.add(i*40);
    var nm = "";
    for (var k=0;k<8;k++){ var b=s.add(k).readU8(); if(!b) break; nm += String.fromCharCode(b); }
    S[nm] = {va:s.add(12).readU32(), vs:s.add(8).readU32()};
  }
  send({t:"secs", v:Object.keys(S)});

  var td = S[".text"] || S[".text\u0000\u0000\u0000"];
  if (!td) { send({t:"fatal", msg:"no .text"}); }
  else {
    var tStart = base.add(td.va);
    var tSize = td.vs;
    var hits = [];
    // 已知 SSL 字符串在 .rdata 靠后位置，对应 .text 也在后半段
    // 从 60% 处开始扫，减少 40% 工作量
    var off = Math.floor(tSize * __START__);
    var end = Math.min(tSize, Math.floor(tSize * __END__));
    var CH = 8*1024*1024;
    var deadline = Date.now() + 20000;
    while (off < end && Date.now() < deadline) {
      var ch = Math.min(CH, end - off);
      try {
        Memory.scanSync(tStart.add(off), ch, "488d05").forEach(function(m){
          var disp = m.address.add(3).readS32();
          var tgt = m.address.add(7).add(disp);
          try {
            var s = tgt.readCString(12);
            if (s && s.indexOf("SSL_write")===0) hits.push({k:"w", at:m.address.toString(), str:tgt.toString()});
            else if (s && s.indexOf("SSL_read")===0) hits.push({k:"r", at:m.address.toString(), str:tgt.toString()});
          } catch(e){}
        });
      } catch(e){}
      off += CH;
      if (off % (64*1024*1024) === 0) send({t:"prog", off:off, end:end, hits:hits.length});
    }
    send({t:"lea", v:hits, scanned:off-Math.floor(tSize*__START__), total:end-Math.floor(tSize*__START__)});
  }
}
"""


def list_containers():
    """Read actual image paths and loaded modules; WXWork is never eligible."""
    import subprocess
    ps = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$rows=@(Get-CimInstance Win32_Process -Filter "Name='WeChatAppEx.exe'" | ForEach-Object {
  $command=$_.CommandLine; $image=$_.ExecutablePath; $sub='main'; $flue=$false
  if($command -match '--utility-sub-type=([\w.\-]+)'){$sub=$matches[1]}
  $kind=if(($image+' '+$command) -match 'RadiumWMPF' -and
           ($image+' '+$command) -notmatch 'WXWork' -and
           ($image+' '+$command) -match '[\\/]xwechat[\\/]'){'xwechat'}else{'wmpf'}
  if($kind -eq 'xwechat'){
    try{$flue=@((Get-Process -Id $_.ProcessId -ErrorAction Stop).Modules |
      Where-Object {$_.ModuleName -ieq 'flue.dll'}).Count -gt 0}catch{}
  }
  [pscustomobject]@{pid=$_.ProcessId;kind=$kind;sub=$sub;flue=$flue}
})
ConvertTo-Json -InputObject $rows -Compress
"""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, text=True, timeout=15,
                           encoding="utf-8", errors="replace",
                           creationflags=0x08000000 if os.name == "nt" else 0)
        if r.returncode != 0:
            return []
        rows = json.loads((r.stdout or "").lstrip("\ufeff") or "[]")
        return rows if isinstance(rows, list) else [rows] if isinstance(rows, dict) else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def select_transport(rows, wanted=0, network_only=False):
    priorities = {"network.mojom.NetworkService": 0}
    if not network_only:
        priorities["flue.mojom.ILinkServiceHost"] = 1
    candidates = [row for row in rows if row.get("kind") == "xwechat"
                  and row.get("flue") is True and row.get("sub") in priorities
                  and isinstance(row.get("pid"), int) and row["pid"] > 0]
    # A launch-time PID can disappear when WeChat rotates NetworkService.
    # Re-enumerate on each attach and move to the replacement automatically.
    return min(candidates, key=lambda row: (priorities[row["sub"]],
               row["pid"] != wanted, row["pid"])) if candidates else None


def pick_pid(frida_mod, wanted=0, network_only=False):
    row = select_transport(list_containers(), wanted, network_only)
    return row["pid"] if row else None


def split_frames(buf, strict=False, check_header=False):
    """从字节流切 [len][wmsg][body] 帧。返回 (frames, consumed)"""
    out = []
    i = 0
    n = len(buf)
    while i + 4 <= n:
        flen = struct.unpack_from("<H", buf, i)[0]
        if flen < 4 or flen > 32768:
            i += 1
            continue
        wmsg = struct.unpack_from("<H", buf, i + 2)[0]
        if strict and wmsg not in KNOWN_WMSGS:
            i += 1
            continue
        if check_header:
            if flen < 8:
                i += 1
                continue
            if i + 8 > n:
                break
            if buf[i + 7] not in (8, 24) or buf[i + 7] > flen:
                i += 1
                continue
        if i + flen > n:
            break
        out.append({"len": flen, "wmsg": wmsg,
                    "body": bytes(buf[i + 4:i + flen]),
                    "raw": bytes(buf[i:i + flen])})
        i += flen
    return out, i


class WebSocketStream:
    """Incremental RFC 6455 binary messages, including masking and continuation."""

    MAX_MESSAGE = 4 * 1024 * 1024

    def __init__(self):
        self.buffer = bytearray()
        self.fragment = None
        self.started = False
        self.ignored = False
        self.closed = False

    def feed(self, data):
        if self.ignored:
            return []
        self.buffer.extend(data)
        out = []
        b = self.buffer
        if not self.started:
            if b and b[0] in (ord("H"), ord("G")):
                end = b.find(b"\r\n\r\n")
                if end < 0:
                    if len(b) > 65536:
                        self.ignored = True
                        b.clear()
                    return []
                header = bytes(b[:end]).lower()
                if b"upgrade: websocket" not in header:
                    self.ignored = True
                    b.clear()
                    return []
                del b[:end + 4]
            self.started = bool(b)
        while len(b) >= 2:
            first, second = b[0], b[1]
            opcode = first & 15
            fin = bool(first & 128)
            if first & 0x70 or opcode not in (0, 1, 2, 8, 9, 10):
                self.ignored = True
                b.clear()
                break
            size = second & 127
            offset = 2
            if size == 126:
                if len(b) < 4:
                    break
                size = int.from_bytes(b[2:4], "big")
                offset = 4
            elif size == 127:
                if len(b) < 10:
                    break
                size = int.from_bytes(b[2:10], "big")
                offset = 10
            if size > self.MAX_MESSAGE or (opcode >= 8 and (size > 125 or not fin)):
                self.ignored = True
                b.clear()
                break
            masked = bool(second & 128)
            header = offset + (4 if masked else 0)
            if len(b) < header + size:
                break
            key = bytes(b[offset:header])
            payload = bytes(b[header:header + size])
            del b[:header + size]
            if masked:
                payload = bytes(v ^ key[i % 4] for i, v in enumerate(payload))
            if opcode == 8:
                self.closed = True
                self.ignored = True
                b.clear()
                self.fragment = None
                break
            if opcode in (9, 10):
                continue
            if opcode == 0:
                if self.fragment is None:
                    continue
                self.fragment.extend(payload)
                if len(self.fragment) > self.MAX_MESSAGE:
                    self.ignored = True
                    b.clear()
                    self.fragment = None
                    break
                if fin:
                    out.append(bytes(self.fragment))
                    self.fragment = None
            elif opcode == 2:
                self.fragment = None if fin else bytearray(payload)
                if fin:
                    out.append(payload)
        return out


class TLSFrameStream:
    """Separate TLS streams by SSL* and direction before decoding WebSockets."""

    def __init__(self, strict=False, on_reset=None):
        self.streams = {}
        self.handshake_probes = {}
        self.strict = strict
        self.on_reset = on_reset

    def _notify_reset(self, ssl):
        if self.on_reset is not None:
            self.on_reset(ssl)

    def connection_usable(self, ssl, direction):
        stream = self.streams.get((ssl, direction))
        pending = any((ssl, d) in self.handshake_probes for d in ('rx', 'tx'))
        return bool(stream and not pending and not stream[0].closed and not stream[0].ignored)

    def _forget_connection(self, ssl):
        self._notify_reset(ssl)
        for direction in ("tx", "rx"):
            self.streams.pop((ssl, direction), None)
            self.handshake_probes.pop((ssl, direction), None)

    def feed(self, ssl, direction, data):
        key = (ssl, direction)
        probe = self.handshake_probes.pop(key, None)
        # Notify immediately, including a split handshake returning zero game
        # frames. A proof must not outlive the transport that supplied it.
        if probe is not None or data[:1] in (b'H', b'G'):
            self._notify_reset(ssl)
        existing = any((ssl, d) in self.streams for d in ("tx", "rx"))
        if probe is not None or (existing and data[:1] in (b"H", b"G")):
            candidate = (probe or b"") + bytes(data)
            prefixes = (b"HTTP/1.", b"GET ")
            if candidate.startswith(prefixes):
                end = candidate.find(b"\r\n\r\n")
                if end < 0 and len(candidate) <= 65536:
                    self.handshake_probes[key] = candidate
                    return []
                if end >= 0:
                    lines = candidate[:end].lower().split(b"\r\n")
                    fields = {k.strip(): v.strip() for line in lines[1:] if b":" in line
                              for k, v in [line.split(b":", 1)]}
                    first = lines[0]
                    is_upgrade = (first.startswith(b"http/1.1 101 ") or
                                  (first.startswith(b"get ") and first.endswith(b" http/1.1")))
                    if is_upgrade and fields.get(b"upgrade") == b"websocket":
                        self._forget_connection(ssl)
            elif any(prefix.startswith(candidate) for prefix in prefixes):
                self.handshake_probes[key] = candidate
                return []
            data = candidate
        if key not in self.streams:
            if len(self.streams) >= 128:
                self._forget_connection(next(iter(self.streams))[0])
            self.streams[key] = (WebSocketStream(), bytearray())
        websocket, app = self.streams[key]
        out = []
        for payload in websocket.feed(data):
            app.extend(payload)
            frames, consumed = split_frames(app, self.strict, check_header=True)
            del app[:consumed]
            for frame in frames:
                frame["direction"] = direction
                frame["ssl"] = ssl
            out.extend(frames)
        if websocket.closed:
            self._forget_connection(ssl)
        elif websocket.ignored:
            self._notify_reset(ssl)
        return out


class DecoderSink:
    """Use the decoder's public WebSocket API to retain SEND/RECV semantics."""

    def __init__(self, decoder, pid):
        self.decoder = decoder
        self.pid = pid
        self.decision_key = None
        self.decision_errors = []
        self.has_drawn = None
        self.phase_seat = None

    def feed(self, frame):
        raw = frame["raw"]
        # An all-zero RFC 6455 mask preserves bytes while identifying client TX.
        mask = 0x80 if frame["direction"] == "tx" else 0
        if len(raw) < 126:
            header = bytes([0x82, mask | len(raw)])
        else:
            header = bytes([0x82, mask | 126]) + struct.pack("!H", len(raw))
        wire = header + (bytes(4) if mask else b"") + raw
        self.decoder.process_raw_data(wire, pid=self.pid)
        seat = getattr(self.decoder, "our_seat", None)
        if seat != self.phase_seat:
            self.has_drawn = None
            self.phase_seat = seat
        wmsg = int.from_bytes(raw[2:4], "little")
        body = raw[raw[7]:]
        if frame["direction"] == "rx":
            if wmsg in (34, 35):
                self.has_drawn = None
            elif wmsg == 36 and len(body) >= 5 and int.from_bytes(body[2:4], "little") == seat:
                self.has_drawn = body[4] not in (0, 255)
            elif wmsg == 38 and len(body) >= 4 and int.from_bytes(body[2:4], "little") == seat:
                self.has_drawn = False
            elif wmsg == 40 and len(body) >= 4 and body[2] == seat:
                # Chi/peng grant a discard without drawing. A kong still needs
                # a replacement-draw frame before selfdraw can be certified.
                self.has_drawn = False

    def decide(self, out):
        snapshot = self.decoder.get_snapshot()
        snapshot.setdefault("has_drawn", self.has_drawn is True)
        request = decision_request(snapshot, self.decoder.dingque_colors)
        if request is None:
            self.decision_key = None
            return None
        key = json.dumps(request, sort_keys=True, ensure_ascii=False)
        if key == self.decision_key:
            return None
        self.decision_key = key
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        http = urllib.request.Request("http://127.0.0.1:8100/decide_state",
                                      data=key.encode("utf-8"),
                                      headers={"Content-Type": "application/json"})
        try:
            with client.open(http, timeout=10) as response:
                result = json.load(response)
        except (OSError, ValueError) as error:
            description = str(error)
            self.decision_errors.append(description)
            with open(os.path.join(out, "decisions.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps({"request": request, "error": description}, ensure_ascii=False) + "\n")
            print("[X] 决策请求失败，继续保存帧: %s" % description, flush=True)
            return None
        with open(os.path.join(out, "decisions.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"request": request, "response": result}, ensure_ascii=False) + "\n")
        print("[建议] %s %s" % (result.get("action_type"), result.get("tile_label", "")), flush=True)
        return result


def protocol_tile(value):
    if isinstance(value, str) and len(value) == 2 and value[0] in "123456789":
        suit = {"万": "wan", "条": "tiao", "筒": "tong"}.get(value[1])
        if suit:
            return {"suit": suit, "rank": int(value[0])}
    if type(value) is int and value >> 4 in (0, 1, 2) and 1 <= value & 15 <= 9:
        return {"suit": ("wan", "tiao", "tong")[value >> 4], "rank": value & 15}
    raise ValueError("invalid protocol tile: %r" % (value,))


def decision_request(snapshot, dingque_colors):
    """Only propose a discard after dingque and a complete confirmed own turn."""
    seat = snapshot.get("our_seat")
    color = dingque_colors.get(seat)
    if (seat not in (0, 1, 2, 3) or snapshot.get("current_turn") != seat
            or not snapshot.get("hand_initialized") or color not in (0, 1, 2)
            or seat in snapshot.get("suspected_won", [])):
        return None
    try:
        hand = [protocol_tile(c) for c in snapshot.get("hand_tiles", [])]
        by_seat = {}
        for player, groups in snapshot.get("player_melds", {}).items():
            converted = []
            for kind, card, source, cards, *_ in groups:
                name = {"碰": "peng", "杠": "gang", "吃": "chi"}[kind]
                tiles = ([protocol_tile(c) for c in cards if c not in (0, 255)]
                         if name == "chi" else [protocol_tile(card)] * (4 if name == "gang" else 3))
                converted.append({"type": name, "tiles": tiles, "from_who": source})
            by_seat[str(player)] = converted
        own = by_seat.pop(str(seat), [])
        if len(hand) + 3 * len(own) != 14:
            return None
        counts = Counter((c["suit"], c["rank"]) for c in hand)
        if any(n > 4 for n in counts.values()):
            return None
        state = {"hand": hand, "melds": own, "opponent_melds": by_seat,
                 "discards": {str(p): [protocol_tile(c) for c in cards]
                              for p, cards in snapshot.get("all_discards", {}).items()},
                 "river": [protocol_tile(c) for c in snapshot.get("river", [])],
                 "my_index": seat, "is_my_turn": True,
                 "has_drawn": snapshot.get("has_drawn") is True,
                 "dingque_suit": (0, 2, 1)[color],
                 "dingque_suits": {str(p): (0, 2, 1)[c] for p, c in dingque_colors.items()
                                   if p in (0, 1, 2, 3) and type(c) is int and c in (0, 1, 2)},
                 "hand_sizes": snapshot.get("player_hand_sizes", {}),
                 "won_players": sorted(snapshot.get("suspected_won", [])),
                 "round_number": snapshot.get("round"),
                 "pending_actions": [], "rule_context": snapshot.get("rule_context", {})}
        return {"state": state, "available": ["discard"], "diagnostic": True}
    except (ValueError, KeyError, TypeError):
        return None


def cmd_probe(args):
    import frida
    pid = pick_pid(frida, args.pid)
    if not pid:
        print("[X] 没有 WeChatAppEx 进程")
        return 1
    print("[*] PID %d" % pid)
    dev = frida.get_local_device()
    session = dev.attach(pid)
    js = PROBE_JS.replace("__MOD__", "flue.dll").replace(
        "__START__", "0.0").replace("__END__", "1.0")
    script = session.create_script(js)
    msgs = []
    script.on("message", lambda m, d: msgs.append(m))
    try:
        script.load()
    except Exception as e:
        print("[X] 脚本加载失败: %r" % (e,))
        print("    这通常是 frida 与目标进程通信的问题（Cabinet.dll 导出缺失）。")
        print("    重试一次，或换一个 WeChatAppEx 进程。")
        try:
            session.detach()
        except Exception:
            pass
        return 1

    done = False
    for _ in range(45):
        time.sleep(1)
        for m in msgs:
            p = m.get("payload") or {}
            if p.get("t") == "lea":
                done = True
        if done:
            break

    for m in msgs:
        p = m.get("payload") or {}
        t = p.get("t")
        if t == "baseinfo":
            print("[*] flue base=%s size=%d MB" % (
                p.get("base"), p.get("size", 0) // 1048576))
            globals()["_BASE"] = int(p.get("base"), 16)
        elif t == "secs":
            print("[*] 段:", [x.rstrip("\x00") for x in p.get("v") or []])
        elif t == "prog":
            print("    ...扫到 %d/%d MB, 命中 %d" % (
                p.get("off", 0) // 1048576, p.get("end", 1) // 1048576, p.get("hits", 0)))
        elif t == "lea":
            v = p.get("v") or []
            print("[*] 扫 %d/%d MB，SSL 字符串引用 %d 处" % (
                p.get("scanned", 0) // 1048576,
                p.get("total", 1) // 1048576, len(v)))
            base = globals().get("_BASE", 0)
            for x in v:
                at = int(x["at"], 16)
                rva = at - base if base else 0
                print("    %s  引用 0x%x (RVA 0x%x)  字符串 0x%x" % (
                    "SSL_write" if x["k"] == "w" else "SSL_read ",
                    at, rva, int(x["str"], 16)))
            if base:
                print("\n[*] 下一步：从引用点往上找函数 prologue，")
                print("    得到函数 RVA 后填进 SSL_RVA_26134")
        elif t == "fatal":
            print("[X] %s" % p.get("msg"))
        elif t == "err":
            print("  [X] %s" % p.get("e"))

    try:
        session.detach()
    except Exception:
        pass
    return 0


def make_capture_js():
    profiles = {str(size): {"version": profile["version"], "fns": [
        {"name": name, "rva": rva, "sig": SSL_SIGNATURES_26134[name]}
        for name, rva in profile["rvas"].items()]}
        for size, profile in TLS_PROFILES.items()}
    return (CAPTURE_JS.replace("__MOD__", "flue.dll")
            .replace("__PROFILES__", json.dumps(profiles)))


def make_sink(pid):
    from decoder.live_decoder import make_decoder
    from utils import game_screenshot
    game_screenshot.set_enabled(False)
    # Direct LiveDecoder construction omits the Sichuan exchange handlers.
    return DecoderSink(make_decoder(seat=None, ruleset="sichuan"), pid)


def save_decoder_state(sink, out):
    if sink is None:
        return None
    snapshot = sink.decoder.get_snapshot()
    snapshot["phase"] = sink.decoder.get_phase()
    snapshot["available_actions"] = sink.decoder.get_available_actions()
    path = os.path.join(out, "decoder_state.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2,
                  default=lambda value: sorted(value) if isinstance(value, set) else str(value))
    print("[*] 解码状态: hand=%d seat=%s round=%s -> %s" % (
        len(snapshot.get("hand_tiles") or []), snapshot.get("our_seat"),
        snapshot.get("round"), path), flush=True)
    return snapshot


def cmd_replay(args):
    """Replay captured TLS chunks through the same stream parser and decoder."""
    os.makedirs(args.out, exist_ok=True)
    transport = TLSFrameStream(strict=args.strict)
    sink = make_sink(args.pid or 17396) if args.decode else None
    counts = Counter()
    index = 0
    with open(args.replay, encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)
            direction = "tx" if record["fn"] == "SSL_write" else "rx"
            for frame in transport.feed(record["ssl"], direction, bytes.fromhex(record["hex"])):
                index += 1
                counts[frame["wmsg"]] += 1
                if args.save:
                    name = "%06d_%s_w%d.bin" % (index, direction, frame["wmsg"])
                    with open(os.path.join(args.out, name), "wb") as saved:
                        saved.write(frame["raw"])
                if sink:
                    sink.feed(frame)
                    if args.decide:
                        sink.decide(args.out)
    state = save_decoder_state(sink, args.out)
    result = {"source": os.path.abspath(args.replay), "frames": index,
              "wmsg": dict(counts), "state": state,
              "decision_errors": sink.decision_errors if sink else []}
    with open(os.path.join(args.out, "ssl_meta.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2,
                  default=lambda value: sorted(value) if isinstance(value, set) else str(value))
    print("[*] 回放完成: %d 帧" % index)
    return 1 if sink and sink.decision_errors else (0 if index else 2)


def cmd_capture(args):
    import frida
    pid = pick_pid(frida, args.pid)
    if not pid:
        print("[X] 没有 WeChatAppEx 进程。先打开微信进游戏。")
        return 1
    print("[*] attach PID %d" % pid)

    if args.v2:
        print("[X] 新媒体版 flue 地址未经验证，未挂钩。当前只支持 26134。")
        return 1
    if args.auto:
        print("[!] --auto 模式暂未接入，先用 --probe-only 查地址")
        return 1

    js = make_capture_js()

    dev = frida.get_local_device()
    session = dev.attach(pid)
    script = session.create_script(js)

    os.makedirs(args.out, exist_ok=True)
    transport = TLSFrameStream(strict=args.strict)
    sink = make_sink(pid) if args.decode else None
    st = {"n": 0, "chunks": 0, "wm": Counter(), "saved": 0,
          "ready": False, "fatal": False, "errors": []}

    def on_message(msg, data):
        if msg.get("type") == "error":
            st["errors"].append(msg.get("description", str(msg)))
            print("[X] Frida: %s" % st["errors"][-1], flush=True)
            st["fatal"] = True
            return
        if msg.get("type") != "send":
            return
        p = msg.get("payload") or {}
        t = p.get("t")

        if t == "base":
            print("[*] flue base=%s size=%d MB" % (
                p.get("v"), p.get("size", 0) // 1048576))
        elif t == "hook":
            print("    hook %-10s @ %s" % (p.get("n"), p.get("at")))
        elif t == "ready":
            print("[OK] %d/%d 个函数已挂" % (p.get("hooked"), p.get("total")))
            st["ready"] = p.get("hooked") == p.get("total") == 2
            st["fatal"] = not st["ready"]
        elif t == "err":
            print("  [X] %s: %s" % (p.get("n"), p.get("e")))
        elif t == "fatal":
            print("  [X] %s" % p.get("msg"))
            st["fatal"] = True
        elif t == "data" and data:
            st["chunks"] += 1
            fn = p.get("fn")
            key = "tx" if fn == "SSL_write" else "rx"
            frames = transport.feed(p["ssl"], key, data)
            for f in frames:
                st["n"] += 1
                st["wm"][f["wmsg"]] += 1
                if sink:
                    sink.feed(f)
                    if args.decide:
                        sink.decide(args.out)
                d = "TX" if key == "tx" else "RX"
                if st["n"] <= args.show:
                    hint = WMSG_HINT.get(f["wmsg"], "")
                    print("  [%s] wmsg=%-6d len=%-6d %s" % (
                        d, f["wmsg"], f["len"], hint), flush=True)
                if args.save:
                    st["saved"] += 1
                    fnm = "%06d_%s_w%d.bin" % (st["n"], key, f["wmsg"])
                    try:
                        with open(os.path.join(args.out, fnm), "wb") as fh:
                            fh.write(f["raw"])
                    except OSError:
                        pass

    try:
        script.on("message", on_message)
        script.load()
        print("[*] 抓 %d 秒，等待游戏数据" % args.seconds)
        for i in range(args.seconds):
            if st["fatal"]:
                break
            time.sleep(1)
            if (i + 1) % 15 == 0:
                print("  ...%ds TLS段=%d 帧=%d" % (i + 1, st["chunks"], st["n"]), flush=True)
                save_decoder_state(sink, args.out)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            session.detach()
        except Exception:
            pass

    save_decoder_state(sink, args.out)
    print("\n[*] 结束，共 %d 帧（落盘 %d）" % (st["n"], st["saved"]))
    if st["wm"]:
        print("wmsg 分布:")
        for w, n in st["wm"].most_common(25):
            print("  %-8d %5d  %s" % (w, n, WMSG_HINT.get(w, "")))
        known = sum(n for w, n in st["wm"].items() if w in KNOWN_WMSGS)
        print("\n白名单内: %d / %d (%.0f%%)" % (
            known, st["n"], 100.0 * known / max(1, st["n"])))
    else:
        print("[!] 0 帧。可能原因：")
        print("    1. 游戏没在牌桌里（没网络动作）")
        print("    2. SSL 函数 RVA 不对（换 --probe-only 重新定位）")
        print("    3. 游戏数据不走这条连接")

    meta = os.path.join(args.out, "ssl_meta.json")
    try:
        with open(meta, "w", encoding="utf-8") as fh:
            json.dump({"pid": pid, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "frames": st["n"], "chunks": st["chunks"],
                       "hook_ready": st["ready"], "errors": st["errors"],
                       "decision_errors": sink.decision_errors if sink else [],
                       "wmsg": dict(st["wm"])},
                      fh, ensure_ascii=False, indent=2)
        print("[*] 清单: %s" % meta)
    except OSError:
        pass
    return 1 if st["fatal"] or (sink and sink.decision_errors) else (0 if st["n"] else 2)


def main():
    ap = argparse.ArgumentParser(description="BoringSSL 明文抓帧")
    ap.add_argument("--pid", type=int, default=0)
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--out", default=OUTDIR)
    ap.add_argument("--auto", action="store_true", help="自动定位 SSL 地址")
    ap.add_argument("--probe-only", action="store_true", help="只定位不抓")
    ap.add_argument("--strict", action="store_true", help="只保留白名单 wmsg")
    ap.add_argument("--v2", action="store_true",
                    help="用新媒体版 flue 地址（178MB, .gxfg 段）")
    ap.add_argument("--save", action="store_true", default=True)
    ap.add_argument("--show", type=int, default=60, help="最多打印几条")
    ap.add_argument("--decode", action="store_true", help="把完整帧送入 LiveDecoder 并输出状态")
    ap.add_argument("--replay", help="离线回放 TLS JSONL 记录")
    ap.add_argument("--decide", action="store_true", help="向本地服务请求诊断建议，不执行动作")
    args = ap.parse_args()
    args.decode = args.decode or args.decide

    if args.replay:
        return cmd_replay(args)
    if args.probe_only:
        return cmd_probe(args)
    return cmd_capture(args)


if __name__ == "__main__":
    sys.exit(main())

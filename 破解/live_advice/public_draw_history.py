"""Count public draws only in a positively bound local four-seat friend hand."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from hashlib import blake2s
import os
from pathlib import Path
import re
from threading import RLock

from live_advice.evening_room_scoring import RULES_SHA256
from live_advice.public_wall import snapshot_wall
from srv.room_rules import fingerprint
from srv.tile_state import tile_code


_SEAT = r"\bpid=\d+\s+(?:>>)?P([0-3])(?:<<)?\[0x[\da-fA-F]+\]"
_DRAW = re.compile(_SEAT + r"\s*\+\s*")
_PLAY = re.compile(_SEAT + r"\s+(出牌|碰|杠) ([1-9])([万筒条])")
_WIN = re.compile(r"\[(自摸|点炮)!!!\] P([0-3]) (?:自摸|胡牌) ([1-9])([万筒条])")
_KONG = re.compile(r"\[杠信息\] P([0-3]) (明杠|暗杠|补杠)")
_ROUND = re.compile(r"局号同步\(服务端绝对值\): 当前第 (\d+) 局 .*Friend_CurrentPlayCount")
_START = re.compile(r"\[第 (\d+) 局开始\].*GameStart")
_DEALER = re.compile(r"庄家\(wBankerID=([0-3])\)=14, 其他=13")
_OWN = re.compile(r"\(座位=([0-3])\)")
_FRESH = timedelta(seconds=8)


def _code(rank, suit):
    return "万筒条".index(suit)*9+int(rank)-1


@dataclass
class _Table:
    opened: datetime
    producer: str
    number: int | None
    room: str | None = None
    room_round: int | None = None
    room_seat: int | None = None
    hero: int | None = None
    dealer: int | None = None
    friend: bool = False
    lacks: dict = field(default_factory=dict)
    history: list = field(default_factory=lambda:[[] for _ in range(4)])
    river: list = field(default_factory=list)
    melds: list = field(default_factory=lambda:[{} for _ in range(4)])
    won: dict = field(default_factory=dict)
    draws: int = 0
    actor: int | None = None
    last_discard: tuple | None = None
    after_seat: int | None = None
    kong_pending: tuple | None = None
    replacement: int | None = None
    updated: datetime | None = None
    invalid: str | None = None

    def fail(self, reason):
        self.invalid = self.invalid or reason

    def seat(self, seat):
        if self.hero is not None and self.hero!=seat:
            self.fail("changed_own_seat")
        self.hero=seat

    def resolve(self, kind, seat, tile):
        if self.kong_pending:
            self.fail("unresolved_kong")
            return
        if seat in self.won:
            self.fail("retired_actor")
            return
        if kind=="draw":
            expected=self.replacement
            if expected is None and self.after_seat is not None:
                expected=next((self.after_seat+n)%4 for n in range(1,5) if (self.after_seat+n)%4 not in self.won)
            if self.actor is not None or expected!=seat or self.draws>=55:
                self.fail("draw_order")
                return
            self.draws+=1
            self.actor=seat
            self.replacement=self.after_seat=self.last_discard=None
        elif kind=="出牌":
            if self.actor!=seat:
                self.fail("discard_order")
                return
            self.history[seat].append(tile)
            self.river.append((seat,tile))
            self.last_discard=(seat,tile)
            self.actor=None
            self.after_seat=seat
        elif kind in ("碰","明杠"):
            source=self.last_discard
            if (self.actor is not None or not self.river or source!=self.river[-1] or source is None or
                    source[0]==seat or source[1]!=tile or tile in self.melds[seat]):
                self.fail("claim_source")
                return
            self.river.pop()
            self.melds[seat][tile]=(kind,source[0])
            self.last_discard=self.after_seat=None
            if kind=="碰":self.actor=seat
            else:self.replacement=seat
        elif kind=="杠":
            self.kong_pending=(seat,tile)
        elif kind in ("暗杠","补杠"):
            old=self.melds[seat].get(tile)
            if self.actor!=seat or (old is not None if kind=="暗杠" else old is None or old[0]!="碰"):
                self.fail("kong_source")
                return
            self.melds[seat][tile]=(kind,seat if old is None else old[1])
            self.actor=None
            self.replacement=seat
            self.last_discard=self.after_seat=None
        elif kind=="自摸":
            if self.actor!=seat:
                self.fail("win_source")
                return
            self.won[seat]=kind
            self.actor=None
            self.after_seat=seat
            self.last_discard=None
        elif kind=="点炮":
            if not self.last_discard or self.last_discard[0]==seat or self.last_discard[1]!=tile:
                self.fail("ambiguous_ron_or_rob")
                return
            if self.after_seat!=self.last_discard[0]:
                self.fail("multiple_ron_order_unverified")
                return
            self.won[seat]=kind
            # In this matched room a single ron continues from the winner.
            self.after_seat=seat


class PublicEventState:
    """Ingest complete local log lines in publication order. Keep only table facts."""
    def __init__(self):
        self.table=None
        self.sync=None
        self.reason="missing_opening"

    def debug_status(self):
        t=self.table
        return {"reason":self.reason,"round_number":t.number if t else None,"draw_count":t.draws if t else None}

    def feed(self,line):
        if not isinstance(line,str) or len(line)<20:return
        if any(s in line for s in ("=== WeileMahjongBot build:","[ROOM] 收到 FRIEND_TEAM_End","[局终]","[重连]")):
            self.table=self.sync=None
            self.reason="ended_or_restarted"
            return
        # Do not parse raw packets, computer vision, or unrelated client logs.
        remote="[RemoteIO:REQ]" in line
        if remote:
            if not self.table or not re.search(r'"available"\s*:\s*\["huanpai"\]',line):return
        elif not any(tag in line for tag in ("局号同步(服务端绝对值)","局开始]", "[ROOM] 房间类型:",
              "[HAND-COUNT]","[换三张]","[HAND-TRACK] 换三张:","[DingQue]","[SendCard]","] +","] 出牌 ","] 碰 ","] 杠 ",
              "[杠信息]","[自摸!!!]","[点炮!!!]")):
            return
        try:stamp=datetime.strptime(line[:19],"%Y-%m-%d %H:%M:%S")
        except ValueError:return
        producer=re.search(r"\bpid=(\d+)\s",line) if not remote else None
        pid=producer[1] if producer else None
        if not remote and pid is None:return
        sync=_ROUND.search(line) if not remote else None
        if sync:
            self.sync=(stamp,pid,int(sync[1]))
            if self.table and self.table.producer==pid:
                if self.table.number is None:self.table.number=int(sync[1])
                elif self.table.number!=int(sync[1]):self.table.fail("round_changed")
            return
        start=_START.search(line) if not remote else None
        if start:
            sync=self.sync
            n=sync[2] if sync and sync[1]==pid and timedelta(0)<=stamp-sync[0]<=_FRESH else None
            # The locally counted round may still belong to the previous match.
            self.table=_Table(stamp,pid,n)
            self.sync=None
            self.reason="awaiting_room"
            return
        t=self.table
        if t is None or t.invalid:return
        if pid is not None and pid!=t.producer:
            t.fail("different_log_writer")
            return
        if stamp<t.opened or t.updated and stamp<t.updated:
            t.fail("out_of_order")
            return
        if remote:
            if t.draws or t.river or t.won or stamp-t.opened>timedelta(minutes=1):return
            room=re.search(r'"room"\s*:\s*"(\d{6})"',line)
            num=re.search(r'"round_number"\s*:\s*(\d+)\b',line)
            seat=re.search(r'"my_index"\s*:\s*([0-3])\b',line)
            if room and num:
                if t.room and (t.room!=room[1] or t.room_round!=int(num[1])):t.fail("room_changed")
                t.room,t.room_round=room[1],int(num[1])
                if seat:
                    if t.room_seat is not None and int(seat[1])!=t.room_seat:t.fail("changed_opening_request_seat")
                    t.room_seat=int(seat[1])
            return
        if "[ROOM] 房间类型:" in line:
            t.friend=bool(re.search(r"房间类型: 亲友房(?:\s|$)",line))
            if not t.friend:t.fail("other_room_type")
            return
        m=_DEALER.search(line)
        if m:
            if t.dealer is not None:t.fail("duplicate_dealer")
            t.actor=t.dealer=int(m[1]);t.updated=stamp
            return
        if ("[换三张]" in line or "[HAND-TRACK] 换三张:" in line) and "换出 " in line:
            m=_OWN.search(line)
            if m:t.seat(int(m[1]))
            return
        if "[SendCard]" in line:
            m=re.search(r"our_seat=([0-3])\b",line)
            if m:t.seat(int(m[1]))
            return
        m=re.search(r"\[DingQue\] P([0-3]) 定缺: ([万筒条])",line)
        if m:
            p,s=int(m[1]),"万筒条".index(m[2])
            if p in t.lacks and t.lacks[p]!=s:t.fail("changed_lack")
            t.lacks[p]=s;t.updated=stamp
            return
        m=_KONG.search(line)
        if m:
            if t.kong_pending is None or t.kong_pending[0]!=int(m[1]):
                t.fail("unmatched_kong_notice")
                return
            seat,tile=t.kong_pending
            t.kong_pending=None;t.resolve(m[2],seat,tile);t.updated=stamp
            return
        m=_DRAW.search(line)
        if m:
            # Only the chair before the plus sign is inspected. The face after it is ignored.
            t.resolve("draw",int(m[1]),None);t.updated=stamp
            return
        m=_PLAY.search(line)
        if m:
            t.resolve(m[2],int(m[1]),_code(m[3],m[4]));t.updated=stamp
            return
        m=_WIN.search(line)
        if m:t.resolve(m[1],int(m[2]),_code(m[3],m[4]));t.updated=stamp

    def for_discard(self,body,*,now=None):
        now=now or datetime.now()
        t=self.table
        def reject(reason):
            self.reason=reason
            return None
        if not isinstance(body,dict) or body.get("diagnostic") or body.get("ruleset")!="sichuan" or body.get("available")!=["discard"]:
            return reject("ineligible_request")
        s=body.get("state")
        if not isinstance(s,dict):return reject("ineligible_request")
        options=s.get("room_options")
        if not isinstance(options,dict) or fingerprint(options)!=RULES_SHA256:return reject("other_rules")
        if any(s.get(k) and s[k]!=["discard"] for k in ("pending_actions","pending","actions")):return reject("mixed_menu")
        if t is None:return reject("missing_opening")
        if t.invalid:return reject(t.invalid)
        if not t.updated or now.tzinfo is not None or not timedelta(0)<=now-t.updated<=_FRESH:return reject("stale_or_future")
        if not t.friend or not t.room or not t.number or t.room_round!=t.number:return reject("no_bound_room")
        me=s.get("my_index")
        if (str(body.get("room") or s.get("room_number") or "")!=t.room or s.get("room_number") and str(s["room_number"])!=t.room
            or s.get("round_number")!=t.number or me!=t.hero or t.room_seat not in (None,t.hero)):
            return reject("scope_mismatch")
        if t.kong_pending or t.actor!=me or t.dealer is None:return reject("not_our_discard")
        if len(t.lacks)!=4 or s.get("dingque_suits")!={str(p):v for p,v in t.lacks.items()}:return reject("lack_mismatch")
        won=s.get("won_players")
        if (not isinstance(won,list) or any(type(p) is not int or p not in range(4) for p in won)
                or sorted(t.won)!=sorted(won) or me in won or len(won)>=3):return reject("winner_mismatch")
        partition=snapshot_wall(dict(s,won_players=[]))
        if not partition:return reject("incomplete_board")
        for p in range(4):
            if list(map(tile_code,s["discards"].get(str(p),[])))!=t.history[p]:return reject("discard_history_mismatch")
            groups=s["melds"] if p==me else s["opponent_melds"].get(str(p),[])
            actual={}
            for g in groups:
                tile=tile_code(g["tiles"][0]);expected=t.melds[p].get(tile)
                if expected is None or tile in actual:return reject("meld_mismatch")
                kind,source=expected
                if g.get("from_who") not in ({source,p} if kind=="补杠" else {source}):return reject("meld_source_mismatch")
                actual[tile]=len(g["tiles"])
            if actual!={tile:3 if k=="碰" else 4 for tile,(k,_) in t.melds[p].items()}:return reject("meld_mismatch")
        if list(map(tile_code,s["river"]))!=[tile for _,tile in t.river]:return reject("river_mismatch")
        wall=55-t.draws
        if wall!=partition["tiles"]-sum(k=="自摸" for k in t.won.values()):return reject("draw_inventory_disagreement")
        self.reason="matched"
        return dict(tiles=wall,reported_tiles=s.get("remaining_tiles"),draw_count=t.draws,source="local_public_draw_events")


class PublicDrawHistory:
    """Tail one ordinary client log on demand. Rotation or truncation requires a new opening."""
    _MAX_BYTES=1024*1024

    def __init__(self,log_path):
        self.path=Path(log_path)
        self.lock=RLock()
        self.events=PublicEventState()
        self.identity=None
        self.offset=0
        self.checkpoint=None

    @staticmethod
    def _marker(stream,offset):
        stream.seek(max(0,offset-64))
        return blake2s(stream.read(min(offset,64)),digest_size=8).digest()

    def for_discard(self,body,*,now=None):
        if (not isinstance(body,dict) or body.get("diagnostic") or body.get("ruleset")!="sichuan"
                or body.get("available")!=["discard"]):return None
        with self.lock:
            try:
                with self.path.open("rb") as stream:
                    stat=os.fstat(stream.fileno())
                    identity=(stat.st_dev,stat.st_ino)
                    if (identity!=self.identity or stat.st_size<self.offset or stat.st_size-self.offset>self._MAX_BYTES
                        or self.checkpoint!=self._marker(stream,self.offset)):
                        self.events=PublicEventState()
                        self.identity=identity
                        self.offset=max(0,stat.st_size-self._MAX_BYTES)
                        stream.seek(self.offset)
                        if self.offset:
                            stream.readline(min(self._MAX_BYTES,stat.st_size-self.offset))
                            self.offset=stream.tell()
                    stream.seek(self.offset)
                    data=stream.read(min(self._MAX_BYTES,max(0,stat.st_size-self.offset)))
                    end=data.rfind(b"\n")+1
                    for line in data[:end].splitlines():
                        self.events.feed(line.decode("utf8",errors="replace"))
                    self.offset+=end
                    self.checkpoint=self._marker(stream,self.offset)
                    if end!=len(data):
                        return None
            except OSError:
                self.events=PublicEventState();self.identity=self.checkpoint=None;self.offset=0
                return None
            return self.events.for_discard(body,now=now)

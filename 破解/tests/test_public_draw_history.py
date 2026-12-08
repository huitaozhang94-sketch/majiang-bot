from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest

from live_advice.public_draw_history import PublicDrawHistory, PublicEventState
from training.evening_room_environment import EveningRoomEnvironment


BASE=datetime(2026,11,18,20,0)
OPTIONS=EveningRoomEnvironment(0)._known_room_options()

def line(second,text):
    ts=BASE+timedelta(seconds=second)
    return f"{ts:%Y-%m-%d %H:%M:%S} [INFO] pid=123   {text}\n"

def tile(code):
    return {"suit":code//9,"rank":code%9+1}

def fixture(self_draw=True):
    lines=[line(0,"局号同步(服务端绝对值): 当前第 3 局 [Friend_CurrentPlayCount]"),
           line(0,"[第 3 局开始] (GameStart, 本地计数)"),line(0,"[ROOM] 房间类型: 亲友房"),
           line(0,"[HAND-COUNT] 初始手牌: 庄家(wBankerID=0)=14, 其他=13"),
           line(1,'[RemoteIO:REQ] {"available": ["huanpai"], "my_index": 0, "round_number": 3, "room": "012345"}'),
           line(1,"[SendCard] our_seat=0")]
    lines.extend(line(2,f"[DingQue] P{p} 定缺: 条 (2)") for p in range(4))
    lines.append(line(3,"P0[0xab] 出牌 5万"))
    if self_draw:
        lines.extend([line(4,"P1[0xcd] + 摸牌(隐藏)"),line(4,"[自摸!!!] P1 自摸 5万")])
    else:lines.append(line(4,"[点炮!!!] P1 胡牌 5万"))
    lines.extend([line(5,"P2[0xee] + 摸牌(隐藏)"),line(5,"P2[0xee] 出牌 2万"),
                  line(6,"P3[0xff] + 摸牌(隐藏)"),line(6,"P3[0xff] 出牌 1筒"),
                  line(7,">>P0<<[0xab] + 本家已摸")])
    body={"ruleset":"sichuan","room":"012345","available":["discard"],"state":{
        "game_over":False,"is_my_turn":True,"hand":list(map(tile,[2,2,3,3,4,5,5,6,6,7,7,8,8,9])),
        "melds":[],"opponent_melds":{},"won_players":[1],"present_seats":[0,1,2,3],"my_index":0,
        "round_number":3,"room_options":OPTIONS,"dingque_suits":{str(p):2 for p in range(4)},
        "river":list(map(tile,[4,1,9])),"discards":{"0":[tile(4)],"2":[tile(1)],"3":[tile(9)]},"remaining_tiles":54}}
    return lines,body

def query(lines,body):
    state=PublicEventState()
    for l in lines:state.feed(l)
    return state.for_discard(body,now=BASE+timedelta(seconds=7))

class PublicDrawTests(unittest.TestCase):
    def test_identical_request_requires_new_publication_to_disambiguate(self):
        z,b=fixture();ron,b2=fixture(False)
        self.assertEqual(b,b2)
        self.assertEqual(query(z,b),{"tiles":51,"draw_count":4,"reported_tiles":54,"source":"local_public_draw_events"})
        self.assertEqual(query(ron,b)["tiles"],52)

    def test_bindings_and_missing_publications(self):
        lines,b=fixture()
        for missing in ("Friend_CurrentPlayCount","GameStart","[ROOM]","[RemoteIO:REQ]","our_seat",
                        "[DingQue] P1","P2[0xee] +","5万\n","本家已摸"):
            with self.subTest(missing=missing):
                self.assertIsNone(query([s for s in lines if missing not in s],b))
        for change in ({"room":"101010"},{"diagnostic":True},{"available":["discard","gang"]},
                       {"state":dict(b["state"],round_number=2)},{"state":dict(b["state"],my_index=3)},
                       {"state":dict(b["state"],game_over=True)},{"state":dict(b["state"],won_players=[])},
                       {"state":dict(b["state"],room_options={})},{"state":dict(b["state"],pending_actions=["peng"])},
                       {"state":dict(b["state"],river=list(reversed(b["state"]["river"])))}):
            with self.subTest(change=list(change)):
                self.assertIsNone(query(lines,dict(b,**change)))
        wrong=deepcopy(b);wrong["state"]["discards"]["3"],wrong["state"]["discards"]["2"]=(
            wrong["state"]["discards"]["2"],wrong["state"]["discards"]["3"])
        self.assertIsNone(query(lines,wrong))
        self.assertIsNone(query(lines+[lines[-1]],b))
        self.assertIsNone(query(lines+[line(7,"[局终] 正常胡")],b))
        self.assertIsNone(query(lines+[line(7,"[重连] 已连接")],b))
        self.assertIsNone(query(lines+[line(7,"[第 3 局开始] (GameStart, 本地计数)")],b))

    def test_clock_prevents_future_and_outdated_snapshots(self):
        state=PublicEventState();lines,b=fixture()
        for l in lines:state.feed(l)
        self.assertIsNone(state.for_discard(b,now=BASE+timedelta(seconds=6)))
        self.assertIsNone(state.for_discard(b,now=BASE+timedelta(seconds=16)))

    def test_public_swap_seat_can_bind_but_conflicting_early_seat_cannot(self):
        lines,b=fixture()
        swap=line(1,"[HAND-TRACK] 换三张: 换出 … 换入 … (座位=0)")
        same=[swap if "our_seat" in l else l for l in lines]
        self.assertEqual(query(same,b)["tiles"],51)
        stale=[l.replace('"my_index": 0','"my_index": 3') for l in same]
        self.assertIsNone(query(stale,b))

    def test_robbed_claim_without_matching_river_abstains(self):
        lines,b=fixture(False)
        self.assertIsNone(query([s.replace("P1 胡牌 5万","P1 胡牌 8条") for s in lines],b))

    def test_single_ron_continues_after_winner_not_payer(self):
        lines,b=fixture(False)
        # Dealer P0 discards and P2 claims ron. P3 draws, then P0.
        lines=[s.replace("P1 胡牌 5万","P2 胡牌 5万") for s in lines if "P2[0xee]" not in s]
        b["state"].update(won_players=[2],river=[tile(4),tile(9)],discards={"0":[tile(4)],"3":[tile(9)]})
        self.assertEqual(query(lines,b)["draw_count"],2)
        bad=[s.replace("P3[0xff] +","P1[0xcd] +") for s in lines]
        self.assertIsNone(query(bad,b))
        multi=lines.copy();pos=next(i for i,s in enumerate(multi) if "[点炮!!!]" in s)
        multi.insert(pos+1,line(4,"[点炮!!!] P1 胡牌 5万"))
        self.assertIsNone(query(multi,b))

    def test_pung_and_supplement_require_the_actual_public_claim_and_replacement_draw(self):
        lines,b=fixture();lines=lines[:next(i for i,s in enumerate(lines) if "出牌" in s)]
        lines=[s.replace("wBankerID=0","wBankerID=1") for s in lines]
        lines.extend([line(3,"P1[0xcd] 出牌 3万"),line(3,">>P0<<[0xab] 碰 3万")])
        s=b["state"];s.update(won_players=[],melds=[{"type":"peng","tiles":[tile(2)]*3,"from_who":1}],
            hand=list(map(tile,[3,3,4,4,5,5,6,6,7,7,8])),discards={"1":[tile(2)]},river=[])
        self.assertEqual(query(lines,b)["tiles"],55)
        wrong=deepcopy(b);wrong["state"]["melds"][0]["from_who"]=3
        self.assertIsNone(query(lines,wrong))
        lines.extend([line(4,"P0[0xab] 出牌 9万"),line(4,"P1[0xcd] + 摸牌(隐藏)"),line(4,"P1[0xcd] 出牌 1万"),
                      line(5,"P2[0xee] + 摸牌(隐藏)"),line(5,"P2[0xee] 出牌 2万"),
                      line(6,"P3[0xff] + 摸牌(隐藏)"),line(6,"P3[0xff] 出牌 1筒"),
                      line(7,"P0[0xab] + 3万"),line(7,"P0[0xab] 杠 3万"),line(7,"[杠信息] P0 补杠"),
                      line(7,"P0[0xab] + 2筒")])
        s.update(melds=[{"type":"gang","tiles":[tile(2)]*4,"from_who":0}],
                 discards={"0":[tile(8)],"1":[tile(2),tile(0)],"2":[tile(1)],"3":[tile(9)]},
                 river=list(map(tile,[8,0,1,9])))
        self.assertEqual(query(lines,b)["draw_count"],5)
        self.assertIsNone(query(lines[:-1],b))
        self.assertIsNone(query([l for l in lines if "[杠信息]" not in l],b))

    def test_unclosed_line_rotation_missing_file_and_repeat(self):
        lines,b=fixture();now=BASE+timedelta(seconds=7)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"ordinary.log";reader=PublicDrawHistory(p)
            self.assertIsNone(reader.for_discard(b,now=now))
            p.write_bytes("".join(lines).rstrip("\n").encode())
            self.assertIsNone(reader.for_discard(b,now=now))
            with p.open("ab") as f:f.write(b"\n")
            self.assertEqual(reader.for_discard(b,now=now)["tiles"],51)
            self.assertEqual(reader.for_discard(b,now=now)["tiles"],51)
            p.rename(p.with_suffix(".1"));p.write_text(lines[-1],"utf8")
            self.assertIsNone(reader.for_discard(b,now=now))
            p.write_bytes("".join(lines).encode())
            self.assertEqual(reader.for_discard(b,now=now)["tiles"],51)

import struct
import subprocess
import sys
import logging
import json
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ssl_capture as capture


def test_network_only_selection_waits_for_actual_network_process(monkeypatch):
    import subprocess
    processes = [types.SimpleNamespace(pid=1, name="WeChatAppEx.exe")]
    device = types.SimpleNamespace(enumerate_processes=lambda: processes)
    frida = types.SimpleNamespace(get_local_device=lambda: device)
    rows = [dict(pid=1, kind="xwechat", sub="main", flue=True)]
    output = types.SimpleNamespace(returncode=0, stdout=json.dumps(rows))
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: output)
    assert capture.pick_pid(frida, network_only=True) is None
    processes.append(types.SimpleNamespace(pid=2, name="WeChatAppEx.exe"))
    rows.append(dict(pid=2, kind="xwechat", sub="network.mojom.NetworkService", flue=True))
    output.stdout = json.dumps(rows)
    assert capture.pick_pid(frida, network_only=True) == 2


def packet(wmsg, body=b"", header_size=8):
    return (struct.pack("<HH", header_size + len(body), wmsg)
            + bytes([0, 0x40, 0, header_size])
            + bytes(header_size - 8) + body)


def websocket(payload, opcode=2, fin=True, mask=None, wide=False):
    size = len(payload)
    tag = 0x80 if mask else 0
    if wide:
        head = bytes([(0x80 if fin else 0) | opcode, tag | 127]) + struct.pack("!Q", size)
    elif size >= 126:
        head = bytes([(0x80 if fin else 0) | opcode, tag | 126]) + struct.pack("!H", size)
    else:
        head = bytes([(0x80 if fin else 0) | opcode, tag | size])
    if mask:
        return head + mask + bytes(v ^ mask[i % 4] for i, v in enumerate(payload))
    return head + payload


def test_observed_masked_heartbeat():
    stream = capture.WebSocketStream()
    assert stream.feed(bytes.fromhex("8290e65ba0eff65b5f10e61ba0e74b4ef30cb65ba0ef")) == [
        bytes.fromhex("1000ffff00400008ad1553e350000000")]


def test_read_heartbeat_survives_every_tls_split():
    wire = bytes.fromhex("820c0c00ffff00400008ad1553e3")
    for boundary in range(1, len(wire)):
        stream = capture.WebSocketStream()
        assert stream.feed(wire[:boundary]) == []
        assert stream.feed(wire[boundary:]) == [bytes.fromhex("0c00ffff00400008ad1553e3")]


def test_extended_and_coalesced_websocket_messages():
    stream = capture.WebSocketStream()
    wire = websocket(b"a" * 260, mask=b"abcd") + websocket(b"b" * 127, wide=True)
    assert stream.feed(wire[:3]) == []
    assert stream.feed(wire[3:]) == [b"a" * 260, b"b" * 127]


def test_websocket_continuation_with_interleaved_ping():
    stream = capture.WebSocketStream()
    wire = (websocket(b"abc", fin=False) + websocket(b"hi", opcode=9)
            + websocket(b"def", opcode=0))
    assert stream.feed(wire) == [b"abcdef"]


def test_http_upgrade_headers_are_not_game_frames():
    stream = capture.WebSocketStream()
    assert stream.feed(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n") == []
    assert stream.feed(b"\r\n" + websocket(b"game")) == [b"game"]


def test_non_websocket_http_body_is_ignored():
    stream = capture.WebSocketStream()
    assert stream.feed(b"HTTP/1.1 200 OK\r\n\r\n" + websocket(b"not game")) == []


def test_transport_keeps_ssl_connections_and_directions_separate():
    transport = capture.TLSFrameStream()
    first = packet(34, b"first")
    second = packet(36, b"other")
    wire = websocket(first)
    assert transport.feed("A", "rx", wire[:5]) == []
    assert [f["raw"] for f in transport.feed("B", "rx", websocket(second))] == [second]
    assert [f["raw"] for f in transport.feed("A", "tx", websocket(second))] == [second]
    assert [f["raw"] for f in transport.feed("A", "rx", wire[5:])] == [first]


def test_transport_preserves_full_headers_and_unknown_room_messages():
    transport = capture.TLSFrameStream()
    raw = packet(4097, b"room", 24) + packet(34, b"start", 24)
    frames = transport.feed("A", "rx", websocket(raw))
    assert [(f["wmsg"], f["len"]) for f in frames] == [(4097, 28), (34, 29)]
    assert b"".join(f["raw"] for f in frames) == raw


def test_strict_split_does_not_stall_at_unknown_incomplete_length():
    raw = packet(34, b"ok")
    frames, consumed = capture.split_frames(b"\xff\x7f\x00\x00" + raw, strict=True)
    assert [f["raw"] for f in frames] == [raw]
    assert consumed == 14


def test_transport_rejects_fake_frame_headers():
    transport = capture.TLSFrameStream()
    junk = struct.pack("<HH", 9, 34) + b"noise"
    assert transport.feed("A", "rx", websocket(junk)) == []


def test_reused_ssl_after_close_clears_both_directions_and_accepts_new_upgrade():
    transport = capture.TLSFrameStream()
    old = packet(34, b"old")
    new = packet(36, b"new")
    assert [f["raw"] for f in transport.feed("A", "rx", websocket(old))] == [old]
    assert transport.feed("A", "tx", websocket(old)[:5]) == []
    assert transport.feed("A", "rx", b"\x88\x00") == []
    assert transport.feed("A", "rx", b"H") == []
    upgrade = b"TTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"
    assert [f["raw"] for f in transport.feed("A", "rx", upgrade + websocket(new))] == [new]
    assert [f["raw"] for f in transport.feed("A", "tx", websocket(new))] == [new]


@pytest.mark.parametrize("split", [1, 4, 5, 7])
def test_new_upgrade_recovers_a_previously_ignored_connection(split):
    transport = capture.TLSFrameStream()
    assert transport.feed("A", "rx", b"HTTP/1.1 200 OK\r\n\r\nplain body") == []
    upgrade = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"
    raw = packet(34, b"new")
    assert transport.feed("A", "rx", upgrade[:split]) == []
    assert [f["raw"] for f in transport.feed("A", "rx", upgrade[split:] + websocket(raw))] == [raw]


def test_reconnect_upgrade_clears_stale_opposite_direction():
    transport = capture.TLSFrameStream()
    assert transport.feed("A", "tx", b"GET / HTTP/1.1\r\n\r\n") == []
    upgrade = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"
    raw = packet(34, b"new")
    assert [f["raw"] for f in transport.feed("A", "rx", upgrade + websocket(raw))] == [raw]
    assert [f["raw"] for f in transport.feed("A", "tx", websocket(raw))] == [raw]


@pytest.mark.parametrize("split", [1, 7, 28, 55])
def test_abrupt_reconnect_replaces_incomplete_old_websocket(split):
    transport = capture.TLSFrameStream()
    raw = packet(34, b"new")
    assert transport.feed("A", "rx", websocket(packet(36, b"old"))[:5]) == []
    upgrade = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"
    assert transport.feed("A", "rx", upgrade[:split]) == []
    assert [f["raw"] for f in transport.feed("A", "rx", upgrade[split:] + websocket(raw))] == [raw]


def test_possible_http_prefix_inside_partial_game_frame_is_returned_to_old_stream():
    transport = capture.TLSFrameStream()
    raw = packet(34, b"HELLO")
    wire = websocket(raw)
    assert transport.feed("A", "rx", wire[:10]) == []
    assert transport.feed("A", "rx", wire[10:11]) == []
    assert [f["raw"] for f in transport.feed("A", "rx", wire[11:])] == [raw]


def test_decoder_bridge_preserves_receive_direction_and_whole_frame():
    received = []

    class Receiver:
        def process_raw_data(self, data, pid):
            received.append((data, pid))

    bridge = capture.DecoderSink(Receiver(), pid=123)
    frame = packet(34, b"game", 24)
    bridge.feed({"raw": frame, "wmsg": 34, "len": 28, "direction": "rx"})
    assert received == [(b"\x82\x1c" + frame, 123)]


def test_decoder_bridge_preserves_send_direction():
    received = []

    class Receiver:
        def process_raw_data(self, data, pid):
            received.append(data)

    bridge = capture.DecoderSink(Receiver(), pid=123)
    frame = packet(200, b"swap", 24)
    bridge.feed({"raw": frame, "wmsg": 200, "len": 28, "direction": "tx"})
    assert received == [b"\x82\x9c\0\0\0\0" + frame]


def test_sichuan_decoder_applies_observed_exchange_before_next_draw(capsys):
    # The compiled decoder replaces stdout with a wrapper owning the same buffer.
    # A child process keeps its stream ownership separate from pytest capture.
    parent_stdout, parent_stderr = sys.stdout, sys.stderr
    previous_logging_disable = logging.root.manager.disable
    program = """
import runpy
import sys
import pytest

namespace = runpy.run_path(sys.argv[1])
try:
    namespace['_assert_observed_sichuan_exchange_before_next_draw']()
except pytest.skip.Exception as exc:
    print(str(exc))
    raise SystemExit(77)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", program, str(Path(__file__).resolve())],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, encoding="utf8", errors="replace", timeout=60,
    )
    assert sys.stdout is parent_stdout and not parent_stdout.closed
    assert sys.stderr is parent_stderr and not parent_stderr.closed
    assert logging.root.manager.disable == previous_logging_disable
    print("parent capture remains writable after native decoder integration")
    assert "parent capture remains writable" in capsys.readouterr().out
    if result.returncode == 77:
        pytest.skip(result.stdout.strip())
    assert result.returncode == 0, result.stdout + result.stderr


def _assert_observed_sichuan_exchange_before_next_draw():
    pytest.importorskip("decoder.live_decoder")
    previous_logging_disable = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        sink = capture.make_sink(123)
        start = bytes.fromhex(
            "010002000101010205060709111316162400c004770000000000604d2f0000000000"
            "e09304000000000020a1070000000000000402")
        raw = packet(34, start, 24)
        sink.feed({"raw": raw, "direction": "rx"})
        sink.decoder.our_seat = 3
        for wmsg, body, direction in [
            (200, "0100111316", "tx"),
            (201, "0300111316", "rx"),
            (202, "02000205070800", "rx"),
        ]:
            sink.feed({"raw": packet(wmsg, bytes.fromhex(body), 24), "direction": direction})
        assert sorted(sink.decoder.get_hand_tiles()) == [1, 1, 1, 2, 5, 5, 6, 7, 7, 8, 9, 22, 36]
        sink.feed({"raw": packet(36, bytes.fromhex("040003000100013303010101"), 24), "direction": "rx"})
        assert sink.has_drawn is True
        sink.feed({"raw": packet(38, bytes.fromhex("05000300160000"), 24), "direction": "rx"})
        sink.feed({"raw": packet(40, bytes.fromhex(
            "1200030207070000001e000000000000000200070007070700000000000000"), 24), "direction": "rx"})
        assert sink.has_drawn is False
    finally:
        logging.disable(previous_logging_disable)


def test_decision_request_uses_hex_tiles_and_meld_provenance():
    state = {"our_seat": 3, "current_turn": 3, "hand_initialized": True,
             "hand_tiles": [1, 1, 1, 2, 5, 5, 6, 8, 9, 0x24, 0x19],
             "player_melds": {3: [("碰", 7, 2, [7, 7, 7, 0], 30)]},
             "all_discards": {2: ["6条"]}, "river": ["4筒"], "round": 1}
    request = capture.decision_request(state, {0: 0, 1: 2, 2: 1, 3: 1})
    assert request["diagnostic"] is True
    assert request["available"] == ["discard"]
    assert request["state"]["hand"][-2:] == [
        {"suit": "tong", "rank": 4}, {"suit": "tiao", "rank": 9}]
    assert request["state"]["melds"] == [{"type": "peng", "tiles": [
        {"suit": "wan", "rank": 7}] * 3, "from_who": 2}]
    assert request["state"]["discards"] == {"2": [{"suit": "tiao", "rank": 6}]}
    assert request["state"]["dingque_suit"] == 2
    assert request["state"]["dingque_suits"] == {"0": 0, "1": 1, "2": 2, "3": 2}


@pytest.mark.parametrize("hand,turn", [([1] * 11, 2), ([1] * 10, 3), ([255] * 11, 3)])
def test_incomplete_or_other_turn_snapshot_does_not_request_a_discard(hand, turn):
    snapshot = {"our_seat": 3, "current_turn": turn, "hand_initialized": True,
                "hand_tiles": hand, "player_melds": {3: [("碰", 7, 2, [7]*3, 30)]}}
    assert capture.decision_request(snapshot, {3: 1}) is None


@pytest.mark.parametrize("flags", [0x40, 0xC8])
def test_offline_parser_processes_saved_frames_instead_of_only_splitting_ws(tmp_path, monkeypatch, capsys, flags):
    import argparse
    import mj_decoder
    received = []

    class NativeDecoder:
        def process_raw_data(self, raw, pid):
            received.append(raw)

        def get_hand_tiles(self):
            return [0x11]

    monkeypatch.setattr(mj_decoder, "_load_codec", lambda: (None, lambda **kw: NativeDecoder(), None, None))
    monkeypatch.setattr(capture, "make_sink", lambda pid: capture.DecoderSink(NativeDecoder(), pid))
    raw = packet(34, b"game", 24)
    raw = raw[:5] + bytes([flags]) + raw[6:]
    (tmp_path / "000001_rx_w34.bin").write_bytes(raw)
    assert mj_decoder.cmd_parse(argparse.Namespace(dir=str(tmp_path), limit=0)) == 0
    assert received == [b"\x82\x1c" + raw]
    assert "1条" in capsys.readouterr().out


def test_unavailable_decision_service_keeps_capture_running_and_records_error(tmp_path, monkeypatch):
    from urllib.error import URLError

    class NativeDecoder:
        dingque_colors = {3: 1}

        def get_snapshot(self):
            return {"our_seat": 3, "current_turn": 3, "hand_initialized": True,
                    "hand_tiles": [1, 1, 1, 2, 3, 4, 5, 5, 6, 6, 7, 7, 8, 9]}

    class OfflineClient:
        def open(self, request, timeout):
            raise URLError("offline")

    monkeypatch.setattr(capture.urllib.request, "build_opener", lambda *args: OfflineClient())
    sink = capture.DecoderSink(NativeDecoder(), pid=123)
    assert sink.decide(str(tmp_path)) is None
    assert len(sink.decision_errors) == 1
    assert "offline" in (tmp_path / "decisions.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("has_drawn,want", [(False, "discard"), (True, "zimo")])
def test_decision_after_peng_cannot_invent_selfdraw(has_drawn, want, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "srv"))
    from srv import decider
    snapshot = {"our_seat": 3, "current_turn": 3, "hand_initialized": True,
                "has_drawn": has_drawn,
                "hand_tiles": [1, 2, 3, 4, 5, 6, 7, 8, 9, 0x21, 0x21],
                "player_melds": {3: [("碰", 0x22, 2, [0x22]*3, 30)]}}
    request = capture.decision_request(snapshot, {3: 1})
    assert decider._decide_state(request)["action_type"] == want

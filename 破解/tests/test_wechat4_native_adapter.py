"""Exercise the archived bridge without attaching to a process or starting UI."""
import importlib
import importlib.util
import logging
import struct
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import ssl_capture


def test_adapter_exposes_installer():
    assert importlib.util.find_spec("wechat4_native_adapter") is not None
    assert callable(importlib.import_module("wechat4_native_adapter").install)


def packet(wmsg, body=b"", header=24):
    return struct.pack("<HH", header + len(body), wmsg) + bytes([0, 64, 0, header]) + bytes(header - 8) + body


def wire(raw, tx=False):
    mask = 128 if tx else 0
    head = (bytes([130, mask | len(raw)]) if len(raw) < 126 else
            bytes([130, mask | 126]) + struct.pack("!H", len(raw)))
    return head + (bytes(4) if tx else b"") + raw


class Decoder:
    def __init__(self):
        self.received = []
        self.state = types.SimpleNamespace(
            get_prev_hand_len=lambda: len(self.received),
            get_prev_discard_counts=lambda: [len(self.received)] * 4,
        )

    def process_raw_data(self, data, pid):
        self.received.append((data, pid))

    def on_frida_message(self, msg, data):
        raise AssertionError("TLS frames must use the public process_raw_data route")


@pytest.fixture
def boundary(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "native_ui"))
    adapter = importlib.import_module("wechat4_native_adapter")
    from PyInstaller.archive.readers import CArchiveReader
    exe = ROOT.parent / "解包/WeileMahjongBot/WeileMahjongBot.exe"
    if not exe.exists():
        pytest.skip("native archived bridge is unavailable")
    code = CArchiveReader(str(exe)).open_embedded_archive("PYZ.pyz").extract("vision.decoder_bridge")
    events = types.ModuleType("decoder.decoder_state")
    for i, name in enumerate(("GAME_START", "DRAW", "DISCARD", "ACTION_AVAILABLE", "ACTION_RESULT",
                              "MY_TURN", "GAME_OVER", "DINGQUE", "SWAP", "SWAP_START")):
        setattr(events, "EVENT_" + name, i)
    native = types.ModuleType("decoder.live_decoder")
    decoder = Decoder()
    made = []
    claimed = []
    owners = set()
    guard = types.SimpleNamespace(
        register=lambda pids: owners.update(pids),
        unregister=lambda pids: owners.difference_update(pids),
    )

    def claim(pid):
        claimed.append(pid)
        if pid in owners:
            return False
        owners.add(pid)
        return True

    def make_decoder(**kwargs):
        made.append(kwargs)
        return decoder

    native.make_decoder = make_decoder
    native._claim_for_attach = claim
    native._attach_guard = lambda: guard
    native.DEFAULT_CONFIG = types.SimpleNamespace(version=20089, abi="classic")
    modules = {
        "decoder": types.ModuleType("decoder"),
        "decoder.decoder_state": events,
        "decoder.live_decoder": native,
        "utils": types.ModuleType("utils"),
        "utils.logger": types.SimpleNamespace(logger=logging.getLogger("native-adapter-test")),
        "comms": types.SimpleNamespace(attach_guard=guard),
    }
    for name, value in modules.items():
        monkeypatch.setitem(sys.modules, name, value)
    namespace = {"__name__": "test_native_bridge", "__file__": str(exe)}
    exec(code, namespace)
    bridge_type = namespace["DecoderBridge"]
    fallback = []

    def original(self, *args, **kwargs):
        fallback.append((args, kwargs))
        return "original-result"

    bridge_type._attach_once = original
    bridge = bridge_type()
    bridge._running = True
    before_after = []
    bridge._try_emit_from_state_change = lambda d, hand, discards, messages: before_after.append(
        (hand, discards, len(d.received), messages))
    desk_bodies = []
    bridge._parse_desk_inf = desk_bodies.append

    class Script:
        def __init__(self):
            self.callback = None
            self.unloaded = False
            self.on_load = lambda: self.send({"t": "ready", "hooked": 2, "total": 2})

        def on(self, name, callback):
            assert name == "message"
            self.callback = callback

        def load(self):
            self.on_load()

        def send(self, payload, data=None):
            self.callback({"type": "send", "payload": payload}, data)

        def tls(self, raw, tx=False, ssl="0x11"):
            self.send({"t": "data", "fn": "SSL_write" if tx else "SSL_read", "ssl": ssl,
                       "n": len(raw)}, raw)

        def unload(self):
            self.unloaded = True

    class Session:
        def __init__(self):
            self.detached = False
            self.callback = None
            self.source = None

        def create_script(self, source):
            self.source = source
            return script

        def on(self, name, callback):
            assert name == "detached"
            self.callback = callback

        def detach(self):
            self.detached = True
            if self.callback:
                self.callback("application-requested", None)

    script = Script()
    session = Session()
    attached = []

    def attach(pid):
        attached.append(pid)
        return session

    frida = types.SimpleNamespace(attach=attach)
    monkeypatch.setitem(sys.modules, "frida", frida)
    monkeypatch.setattr(ssl_capture, "pick_pid", lambda module, wanted=0, **kw: wanted or 17396)
    monkeypatch.setattr(adapter, "READY_TIMEOUT", 0.01)
    adapter.install(namespace)
    yield types.SimpleNamespace(**locals())
    if bridge._running:
        bridge.stop()


def attach(b, pid=None):
    return b.bridge._attach_once(pid, None, 0x3A8C500, None, "sichuan", 1)


def test_ready_commits_native_lifecycle_and_stop_releases_claim(boundary):
    b = boundary
    before = b.bridge._create_message_handler.__func__
    assert attach(b) is True
    assert b.bridge.is_connected() is True
    assert b.bridge._decoder is b.decoder
    assert b.bridge._wmpf_version == 26134
    assert b.bridge._wmpf_supported is True
    assert b.bridge._hooked_pids == [17396]
    assert b.owners == {17396}
    assert b.made == [{"seat": None, "ruleset": "sichuan"}]
    assert b.session.source == ssl_capture.make_capture_js()
    assert b.bridge._create_message_handler.__func__ is before
    b.bridge.stop()
    assert b.bridge.is_connected() is False
    assert b.session.detached
    assert not b.owners
    assert b.bridge._scripts == []


def test_ready_records_selected_26318_profile(boundary):
    b = boundary
    b.script.on_load = lambda: b.script.send({
        "t": "ready", "hooked": 2, "total": 2, "version": 26318})
    assert attach(b) is True
    assert b.bridge._wmpf_version == 26318


@pytest.mark.parametrize("status", [
    {"t": "ready", "hooked": 1, "total": 2},
    {"t": "ready", "hooked": 2, "total": 3},
    {"t": "fatal", "msg": "entry signature mismatch"},
    None,
])
def test_incomplete_hooks_never_connect_and_cleanup(boundary, status):
    b = boundary

    def loaded():
        assert not b.bridge.is_connected()
        if status:
            b.script.send(status)

    b.script.on_load = loaded
    assert attach(b) is False
    assert not b.bridge.is_connected()
    assert b.script.unloaded and b.session.detached
    assert not b.owners and not b.fallback
    assert b.bridge._sessions == []


@pytest.mark.parametrize("reason", ["unsupported flue image size: 1234"])
def test_other_versions_cleanup_and_preserve_original_fallback(boundary, reason):
    b = boundary
    b.script.on_load = lambda: b.script.send({"t": "fatal", "msg": reason})
    assert attach(b) == "original-result"
    assert b.script.unloaded and b.session.detached
    assert not b.owners
    assert len(b.fallback) == 1


def test_game_started_after_panel_retries_compatibility_adapter(boundary, monkeypatch):
    b = boundary
    monkeypatch.setattr(ssl_capture, "pick_pid", lambda *args, **kw: None)
    assert attach(b) is False
    assert not b.fallback
    monkeypatch.setattr(ssl_capture, "pick_pid", lambda *args, **kw: 17396)
    assert attach(b) is True
    assert b.bridge.is_connected()


def test_missing_flue_is_retried_instead_of_entering_blocking_legacy_scan(boundary):
    b = boundary
    b.script.on_load = lambda: b.script.send({"t": "fatal", "msg": "no flue.dll"})
    assert attach(b) is False
    assert b.script.unloaded and b.session.detached
    assert not b.fallback


def test_real_native_callback_sees_before_after_and_receive_send_ids(boundary):
    b = boundary
    assert attach(b) is True
    first = packet(34, b"start")
    second = packet(200, b"swap")
    third = packet(36, bytes(range(160)))
    incoming = wire(first) + wire(third)
    b.script.tls(incoming[:9])
    assert b.decoder.received == []
    b.script.tls(wire(second, True), True)
    b.script.tls(incoming[9:])
    assert b.decoder.received == [(wire(second, True), 17396),
                                  (wire(first), 17396), (wire(third), 17396)]
    assert b.before_after == [
        (0, [0, 0, 0, 0], 1, [(200, "SEND")]),
        (1, [1, 1, 1, 1], 2, [(34, "RECV")]),
        (2, [2, 2, 2, 2], 3, [(36, "RECV")]),
    ]


def test_current_native_replacement_evidence_reaches_bridge_rule_context(boundary):
    b = boundary
    snapshot = {'our_seat': 2, 'round': 8, 'current_turn': 2, 'hand_initialized': True,
        'hand_tiles': [0x21,0x21,0x23,0x24,0x25,0x27,0x28,0x29],
        'player_melds': {2: [('碰',3,0,[3]*3,0),('杠',8,2,[8]*4,0)]}, 'suspected_won': []}
    b.decoder.our_seat = 2
    b.decoder.get_snapshot = lambda: snapshot
    b.decoder.get_last_send_gang = lambda: True
    b.decoder.get_rule_context = lambda: {'opened': True, 'has_dou': True}
    assert attach(b) is True
    b.script.tls(wire(packet(36, b'\0\0\2\0\x28' + bytes(7))))
    rules = b.bridge.get_rule_context()
    assert rules['opened'] is True and rules['has_dou'] is True
    assert rules['current_draw']['tile'] == 16
    assert rules['current_draw']['replacement'] is True
    # A discard acknowledgement clears the evidence even if snapshot lags.
    b.script.tls(wire(packet(38, b'\0\0\2\0' + bytes(8))))
    assert 'current_draw' not in b.bridge.get_rule_context()


@pytest.mark.parametrize('boundary_event', ['handshake','partial_handshake','close','other_ssl','detach',
                                          'same_read_close','same_read_invalid'])
def test_replacement_evidence_expires_at_transport_boundaries(boundary,boundary_event):
    b=boundary
    b.decoder.our_seat=2
    b.decoder.get_snapshot=lambda:{'our_seat':2,'round':8,'current_turn':2,'hand_initialized':True,
        'hand_tiles':[0x21,0x21,0x23,0x24,0x25,0x27,0x28,0x29],
        'player_melds':{2:[('碰',3,0,[3]*3,0),('杠',8,2,[8]*4,0)]},'suspected_won':[]}
    b.decoder.get_last_send_gang=lambda:True
    b.decoder.get_rule_context=lambda:{'opened':True,'has_dou':True}
    assert attach(b) is True
    b.script.tls(wire(packet(36,b'\0\0\2\0\x28'+bytes(7))))
    assert 'current_draw' in b.bridge.get_rule_context()
    during=[]
    if boundary_event.startswith('same_read'):
        previous=b.bridge._try_emit_from_state_change
        def inspect_during_delivery(*args):
            during.append(b.bridge._native_draw_source._draw_tracker.current(b.decoder.get_snapshot()))
            return previous(*args)
        b.bridge._try_emit_from_state_change=inspect_during_delivery
    if boundary_event=='handshake':b.script.tls(b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n')
    elif boundary_event=='partial_handshake':b.script.tls(b'HT')
    elif boundary_event=='close':b.script.tls(bytes([0x88,0]))
    elif boundary_event=='other_ssl':b.script.tls(wire(packet(65535)),ssl='0x22')
    elif boundary_event=='detach':b.session.callback('process-terminated',None)
    elif boundary_event=='same_read_close':b.script.tls(wire(packet(36,b'\0\0\2\0\x28'+bytes(7)))+bytes([0x88,0]))
    elif boundary_event=='same_read_invalid':b.script.tls(wire(packet(36,b'\0\0\2\0\x28'+bytes(7)))+bytes([0xff,0]))
    assert 'current_draw' not in b.bridge.get_rule_context()
    if boundary_event.startswith('same_read'):
        assert during and all(p is None for p in during)


def test_new_handshake_and_new_draw_in_same_read_can_publish_fresh_evidence(boundary):
    b=boundary
    b.decoder.our_seat=2
    b.decoder.get_snapshot=lambda:{'our_seat':2,'round':8,'current_turn':2,'hand_initialized':True,
        'hand_tiles':[0x21,0x21,0x23,0x24,0x25,0x27,0x28,0x29],
        'player_melds':{2:[('碰',3,0,[3]*3,0),('杠',8,2,[8]*4,0)]},'suspected_won':[]}
    b.decoder.get_last_send_gang=lambda:True
    b.decoder.get_rule_context=lambda:{'opened':True,'has_dou':True}
    assert attach(b) is True
    draw=wire(packet(36,b'\0\0\2\0\x28'+bytes(7)))
    b.script.tls(draw)
    handshake=b'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n'
    b.script.tls(handshake+draw)
    assert b.bridge.get_rule_context()['current_draw']['tile']==16
    assert b.bridge._decoder is b.decoder
    with pytest.raises(AssertionError):
        b.decoder.on_frida_message({}, b"")


def test_desk_info_uses_body_without_transport_or_proto_headers(boundary):
    b = boundary
    assert attach(b) is True
    b.script.tls(wire(packet(1001, b"room details")))
    assert b.desk_bodies == [b"room details"]


def test_early_data_waits_for_ready_and_native_state_commit(boundary):
    b = boundary

    def loaded():
        b.script.tls(wire(packet(34, b"start")))
        assert not b.bridge.is_connected()
        assert not b.decoder.received
        b.script.send({"t": "ready", "hooked": 2, "total": 2})

    b.script.on_load = loaded
    assert attach(b) is True
    assert b.before_after == [(0, [0, 0, 0, 0], 1, [(34, "RECV")])]


def test_detached_event_allows_existing_native_reconnect_and_teardown(boundary):
    b = boundary
    assert attach(b) is True
    dead = b.bridge._detach_event
    assert not dead.is_set()
    b.session.callback("process-terminated", None)
    assert dead.is_set()
    b.bridge._teardown_attach()
    assert b.script.unloaded and b.session.detached
    assert not b.owners
    assert not b.bridge.is_connected()


def test_stop_during_script_load_does_not_publish_late_connection(boundary):
    b = boundary

    def loaded():
        b.bridge.stop()
        b.script.send({"t": "ready", "hooked": 2, "total": 2})

    b.script.on_load = loaded
    assert attach(b) is False
    assert not b.bridge.is_connected()
    assert b.script.unloaded and b.session.detached
    assert not b.owners


def test_claim_conflict_does_not_attach_or_fall_back(boundary):
    b = boundary
    b.owners.add(17396)
    assert attach(b) is False
    assert b.attached == []
    assert b.owners == {17396}
    assert not b.fallback


def test_installer_is_idempotent_and_explicit_pid_is_preserved(boundary):
    b = boundary
    installed = b.bridge_type._attach_once
    b.adapter.install(b.namespace)
    assert b.bridge_type._attach_once is installed
    assert attach(b, 999) is True
    assert b.attached == [999]
    assert b.bridge._pid == 999


def test_stop_during_guard_registration_does_not_leave_a_stale_claim(boundary):
    b = boundary
    register = b.guard.register
    stopping = []

    def delayed_register(pids):
        worker = threading.Thread(target=b.bridge.stop)
        stopping.append(worker)
        worker.start()
        # The guard can perform I/O; let concurrent stop reach the commit lock.
        worker.join(0.03)
        register(pids)

    b.guard.register = delayed_register
    attach(b)
    for worker in stopping:
        worker.join(1)
        assert not worker.is_alive()
    assert not b.bridge.is_connected()
    assert not b.owners


def test_empty_body_still_reaches_native_event_id_parser(boundary):
    b = boundary
    assert attach(b) is True
    b.script.tls(wire(packet(34)))
    assert b.before_after == [(0, [0, 0, 0, 0], 1, [(34, "RECV")])]


def test_attach_exception_releases_the_claim(boundary, monkeypatch):
    b = boundary

    def fail(pid):
        raise RuntimeError("process exited")

    monkeypatch.setattr(b.frida, "attach", fail)
    assert attach(b) is False
    assert not b.bridge.is_connected()
    assert not b.owners


def test_decode_exception_tears_down_published_native_state(boundary, monkeypatch):
    b = boundary

    def fail(data, pid):
        raise RuntimeError("decoder rejected frame")

    monkeypatch.setattr(b.decoder, "process_raw_data", fail)

    def loaded():
        b.script.tls(wire(packet(34, b"start")))
        b.script.send({"t": "ready", "hooked": 2, "total": 2})

    b.script.on_load = loaded
    assert attach(b) is False
    assert not b.bridge.is_connected()
    assert b.script.unloaded and b.session.detached
    assert not b.owners


@pytest.mark.parametrize("failure", ["script-error", "fatal", "hook-error", "decode-error", "event-error"])
def test_active_callback_failure_wakes_native_reconnect_and_closes_ingress(boundary, monkeypatch, failure):
    b = boundary
    assert attach(b) is True
    dead = b.bridge._detach_event
    assert not dead.is_set()

    def fail(*args, **kwargs):
        raise RuntimeError("callback consumer failed")

    if failure == "script-error":
        b.script.callback({"type": "error", "description": "script crashed"}, None)
    elif failure == "fatal":
        b.script.send({"t": "fatal", "msg": "TLS capture failed"})
    elif failure == "hook-error":
        b.script.send({"t": "err", "n": "SSL_read", "e": "memory access failed"})
    elif failure == "decode-error":
        monkeypatch.setattr(b.decoder, "process_raw_data", fail)
        b.script.tls(wire(packet(34, b"start")))
    else:
        monkeypatch.setattr(b.bridge, "_try_emit_from_state_change", fail)
        b.script.tls(wire(packet(34, b"start")))

    assert dead.is_set()
    count = len(b.decoder.received)
    b.script.tls(wire(packet(36, b"another draw")))
    assert len(b.decoder.received) == count
    # This is the existing native reconnect loop's cleanup step.
    b.bridge._teardown_attach()
    assert not b.bridge.is_connected()
    assert b.script.unloaded and b.session.detached
    assert not b.owners

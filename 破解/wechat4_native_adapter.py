"""Connect the native DecoderBridge to the verified flue 26134 TLS transport.

Installed after vision.decoder_bridge executes. Only _attach_once is wrapped;
the native decoder, UI event synthesis, stop, and reconnect loop remain intact.
"""
import functools
import struct
import threading
import time

import ssl_capture
try:
    from native_draw_context import CurrentDrawTracker
except ModuleNotFoundError as error:
    if error.name != 'native_draw_context':
        raise
    from engine.draw_context import CurrentDrawTracker

READY_TIMEOUT = 3.0
MAX_PENDING_BYTES = 4 * 1024 * 1024


def _event_wire(frame):
    # The native event parser expects [wmsg][body], unlike the decoder's full
    # [length][wmsg][header][body] protocol. Never feed this event view to it.
    raw = frame["raw"]
    payload = raw[2:4] + raw[raw[7]:]
    tx = frame["direction"] == "tx"
    mask = 128 if tx else 0
    if not tx and len(payload) < 6:
        # The native parser rejects records shorter than eight bytes. A legal
        # extended WS length retains even an empty body without inventing bytes.
        head = bytes([130, 127]) + struct.pack("!Q", len(payload))
    elif len(payload) < 126:
        head = bytes([130, mask | len(payload)])
    else:
        head = bytes([130, mask | 126]) + struct.pack("!H", len(payload))
    return head + (bytes(4) if tx else b"") + payload


class _FrameDecoder:
    """A callback-local view; the actual native decoder is never monkeypatched."""

    def __init__(self, decoder, pid):
        self._decoder = decoder
        self._sink = ssl_capture.DecoderSink(decoder, pid)
        self._draw_tracker = CurrentDrawTracker()

    def __getattr__(self, name):
        return getattr(self._decoder, name)

    def on_frida_message(self, message, data):
        frame = message["payload"]["_wechat4_frame"]
        self._sink.feed(frame)
        self._draw_tracker.observe(frame, self._decoder)


class _TLSCallback:
    def __init__(self, pid, on_failure):
        self.pid = pid
        self.on_failure = on_failure
        self.ready = threading.Event()
        self.lock = threading.RLock()
        self.on_transport_reset = None
        self.transport = ssl_capture.TLSFrameStream(on_reset=self._transport_reset)
        self.error = None
        self.unsupported = False
        self.hooks_ready = False
        self.version = 26134
        self.closed = False
        self.pending = []
        self.pending_bytes = 0
        self.handler = None
        self.sequence = 0

    def _transport_reset(self, ssl=None):
        if self.on_transport_reset is not None:
            self.on_transport_reset(ssl)

    def close(self):
        with self.lock:
            self._transport_reset()
            self.closed = True
            self.pending.clear()
            self.pending_bytes = 0
            self.handler = None
            self.ready.set()

    def _fail(self, reason):
        self.error = str(reason)
        self.hooks_ready = False
        self.close()
        # The native attach loop waits on its detach event after activation.
        # Wake it for script/decoder failures too, so it clears stale state and
        # reconnects even when the process and Frida session remain alive.
        self.on_failure(self.error)

    def __call__(self, message, data):
        with self.lock:
            if self.closed:
                return
            if message.get("type") == "error":
                self._fail(message.get("description", "TLS script error"))
                return
            payload = message.get("payload")
            if message.get("type") != "send" or not isinstance(payload, dict):
                return
            kind = payload.get("t")
            if kind == "fatal":
                reason = str(payload.get("msg", "TLS initialization failed"))
                self.unsupported = (reason == "no flue.dll" or
                                    reason.startswith("unsupported flue image size:"))
                self._fail(reason)
            elif kind == "err":
                self._fail(f"{payload.get('n', 'TLS hook')}: {payload.get('e', 'capture failed')}")
            elif kind == "ready":
                self.version = payload.get("version", 26134)
                self.hooks_ready = payload.get("hooked") == 2 and payload.get("total") == 2
                if not self.hooks_ready:
                    self._fail("TLS hooks are not ready (requires 2/2)")
                self.ready.set()
            elif kind == "data" and data:
                direction = {"SSL_read": "rx", "SSL_write": "tx"}.get(payload.get("fn"))
                if direction is None or not payload.get("ssl") or payload.get("n") != len(data):
                    return
                item = (str(payload["ssl"]), direction, bytes(data))
                if self.handler is None:
                    self.pending_bytes += len(data)
                    if self.pending_bytes > MAX_PENDING_BYTES:
                        self._fail("TLS data exceeded initialization buffer")
                        return
                    self.pending.append(item)
                else:
                    self._feed(item)

    def _feed(self, item):
        try:
            frames = self.transport.feed(*item)
            usable = self.transport.connection_usable(item[0], item[1])
            for frame in frames:
                if self.closed:
                    return False
                # A close/invalid tail can follow RX36 in the same read. Still
                # deliver native packets, but never publish a proof from that
                # already closed transport, even during handler callbacks.
                frame['_transport_usable'] = usable
                self.sequence += 1
                data = _event_wire(frame)
                message = {"type": "send", "payload": {
                    "type": "data", "pid": self.pid, "seq": self.sequence,
                    "len": len(data), "_wechat4_frame": frame,
                }}
                # The native wrapper reads state BEFORE this call, then the
                # proxy decodes, then the wrapper emits state changes.
                self.handler(message, data)
            if not usable:
                self._transport_reset(item[0])
            return not self.closed
        except Exception as error:
            self._fail(f"TLS callback failed: {error}")
            return False

    def activate(self, handler):
        with self.lock:
            if self.closed:
                return False
            self.handler = handler
            pending, self.pending = self.pending, []
            self.pending_bytes = 0
            for item in pending:
                if not self._feed(item):
                    return False
            return True


def install(namespace):
    """Install once into an already initialized vision.decoder_bridge module."""
    bridge_type = namespace["DecoderBridge"]
    original = bridge_type._attach_once
    if getattr(original, "_wechat4_tls_adapter", False):
        return
    logger = namespace["logger"]
    original_rules = bridge_type.get_rule_context

    @functools.wraps(original_rules)
    def rule_context(self):
        context = dict(original_rules(self) or {})
        context.pop('current_draw', None)
        with self._lock:
            source = getattr(self, '_native_draw_source', None)
            if source is not None and self._decoder is source._decoder:
                proof = source._draw_tracker.current(self._decoder.get_snapshot())
                if proof is not None:
                    context['current_draw'] = proof
            return context

    bridge_type.get_rule_context = rule_context

    @functools.wraps(original)
    def attach_once(self, pid, seat, hook_offset, hook_offset_server, ruleset, attempt):
        import frida
        from decoder import live_decoder

        def fallback():
            return original(self, pid, seat, hook_offset, hook_offset_server, ruleset, attempt)

        if self._stop_requested:
            return False
        selected = ssl_capture.pick_pid(frida, pid or 0, network_only=True)
        if selected is None:
            return False
        if not live_decoder._claim_for_attach(selected):
            return False
        dead = threading.Event()

        def capture_failed(reason):
            dead.set()
            logger.error(f"[DecoderBridge] TLS capture failed: PID={selected} {reason}")

        callback = _TLSCallback(selected, capture_failed)
        session = script = None
        published = False

        def detached(reason, crash=None):
            callback.close()
            dead.set()
            logger.warning("[DecoderBridge] TLS session detached: PID=%s reason=%s", selected, reason)

        def cleanup():
            callback.close()
            if script is not None:
                try:
                    script.unload()
                except Exception:
                    pass
            if session is not None:
                try:
                    session.detach()
                except Exception:
                    pass
            try:
                guard = live_decoder._attach_guard()
                if guard is not None:
                    guard.unregister([selected])
            except Exception:
                pass

        try:
            session = frida.attach(selected)
            session.on("detached", detached)
            script = session.create_script(ssl_capture.make_capture_js())
            script.on("message", callback)
            script.load()
            callback.ready.wait(READY_TIMEOUT)
            if not callback.hooks_ready or callback.error or dead.is_set():
                unsupported = callback.unsupported
                logger.warning("[DecoderBridge] TLS attach rejected: PID=%s %s", selected,
                               callback.error or "hook readiness timed out")
                cleanup()
                return fallback() if unsupported and callback.error != "no flue.dll" and not self._stop_requested else False

            decoder = live_decoder.make_decoder(seat=seat, ruleset=ruleset)
            frame_decoder = _FrameDecoder(decoder, selected)
            callback.on_transport_reset = frame_decoder._draw_tracker.clear
            handler = self._create_message_handler(frame_decoder)
            with self._lock:
                if self._stop_requested or dead.is_set():
                    commit = False
                else:
                    self._decoder = decoder
                    self._native_draw_source = frame_decoder
                    self._sessions = [session]
                    self._scripts = [script]
                    self._pid = selected
                    self._hooked_pids = [selected]
                    self._wmpf_version = callback.version
                    self._wmpf_supported = True
                    self._attach_ts = time.time()
                    self._last_stale_warn = 0.0
                    self._stale_warn_count = 0
                    self._detach_event = dead
                    published = commit = True
                    # Stop unregisters under the same native lock. Register
                    # before releasing it so a concurrent stop cannot leave
                    # behind a newly registered, already detached PID.
                    try:
                        from comms import attach_guard
                        attach_guard.register([selected])
                    except Exception as error:
                        logger.debug("[DecoderBridge] TLS attach_guard registration: %s", error)
            if not commit:
                cleanup()
                return False
            if not callback.activate(handler):
                self._teardown_attach()
                return False
            logger.info("[DecoderBridge] TLS decoder ready (PID=%s, WMPF=%s, hooks=2/2)", selected, callback.version)
            return True
        except Exception as error:
            logger.error("[DecoderBridge] TLS attach failed: PID=%s %s", selected, error)
            if published:
                self._teardown_attach()
            cleanup()
            return False

    attach_once._wechat4_tls_adapter = True
    bridge_type._attach_once = attach_once

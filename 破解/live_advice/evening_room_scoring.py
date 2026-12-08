"""Explicit scoring dependency for the observed 2026-11-17 evening rules.

Install once during process startup, before importing decision consumers. The
same dependency then serves native values and terminal feature extraction.
The old module remains available as ``legacy`` with its original behavior.

The complete 511135 option packet is recorded in the evening16 request audit.
Its sole difference from the previous verified packet is the huazhu recipient
restriction. The official-client explanation is recorded under
diagnostics/20261117-huazhu-rule-evidence/evidence.json. It changes flow-end
recipients and leaves the existing clear16 hand-scoring contract applicable.
The complete options determine applicability across real room identifiers.
"""
import hashlib
import importlib
from pathlib import Path
import sys
from types import ModuleType


VERSION = 'evening-room-scoring-20261118-v1'
PROFILE = 'friend-evening-options-20261117-clear16-v1'
OBSERVED_REFERENCE_ROOM = '511135'
SCOPE = 'full_options'
RULES_SHA256 = '36eb184e72028ddfd7b1e864bd62757b613d84a70d43c2f40d3aba5170b751e3'


class _EveningRoomRules(ModuleType):
    def __init__(self, legacy):
        super().__init__('room_rules', __doc__)
        self.legacy = legacy
        self.__file__ = __file__
        self.KEY = legacy.KEY
        self.PROFILE = legacy.PROFILE
        self.RULES_SHA256 = legacy.RULES_SHA256
        self.fingerprint = legacy.fingerprint
        self.version = VERSION

    def __getattr__(self, name):
        return getattr(self.legacy, name)

    def bind(self, body):
        # The legacy binder removes supplied markers and independently binds
        # its original room. The evening rules require a complete packet match.
        bound = self.legacy.bind(body)
        state = bound.get('state')
        if (isinstance(state, dict)
                and self.fingerprint(state.get('room_options') or {}) == RULES_SHA256):
            return dict(bound, state=dict(state, **{self.KEY: PROFILE}))
        return bound

    def clear_multiplier(self, state):
        if (state.get(self.KEY) == PROFILE
                and self.fingerprint(state.get('room_options') or {}) == RULES_SHA256):
            return 16
        return self.legacy.clear_multiplier(state)

    def describe(self, body):
        state = self.bind(body).get('state') or {}
        options = state.get('room_options') or {}
        return {
            'version': VERSION, 'room': str(body.get('room')),
            'scope': SCOPE, 'observed_reference_room': OBSERVED_REFERENCE_ROOM,
            'profile': state.get(self.KEY),
            'options_sha256': self.fingerprint(options),
            'huazhu_ready_only': options.get('byChaHuaZhuXianZhi'),
            'clear_multiplier': self.clear_multiplier(state),
        }

    def source_metadata(self):
        def source(path):
            path = Path(path).resolve()
            return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        return {'version': VERSION, 'overlay': source(__file__), 'legacy': source(self.legacy.__file__)}


def make_adapter(legacy):
    """Build an isolated dependency without changing the module registry."""
    return _EveningRoomRules(legacy)


def install():
    """Select this dependency before native consumers import room_rules.

    A fresh offline worker or service entry point owns this explicit startup
    choice. Late installation raises because existing imported references
    would otherwise keep a second scoring implementation alive.
    """
    legacy = importlib.import_module('room_rules')
    if isinstance(legacy, _EveningRoomRules):
        return legacy
    consumers = sorted(
        name for name, module in tuple(sys.modules.items())
        if isinstance(module, ModuleType) and vars(module).get('RR') is legacy
    )
    if consumers:
        raise RuntimeError('install evening scoring before importing consumers: ' + ', '.join(consumers))
    adapter = make_adapter(legacy)
    sys.modules['room_rules'] = adapter
    return adapter

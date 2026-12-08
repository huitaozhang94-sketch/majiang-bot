"""Retain first-offer tracking when the local client handles opening choices."""

import hashlib
import json

from live_advice import adapter_v2
from live_advice.adapter_v2 import ManualCashAdvice
from live_advice.public_wall import snapshot_wall
from training.recorded_native_profile import CONTROLS


OPENING = {'huanpai', 'dingque', 'dingquewan', 'dingquetong', 'dingquetiao'}
WIN_PROMPT = {'hu', 'tang', 'zimo'}


def install_with_opening_tracker(install):
    original = adapter_v2.ManualCashAdvice
    try:
        adapter_v2.ManualCashAdvice = OpeningTrackedCashAdvice
        return install()
    finally:
        adapter_v2.ManualCashAdvice = original


def verified_first_discard(state, available, seat):
    if (available != {'discard'} or state.get('remaining_tiles') != 55
            or state.get('pending_tile') is not None):
        return False
    lacks = state.get('dingque_suits')
    own_lack = state.get('dingque_suit')
    if (not isinstance(lacks, dict) or type(own_lack) is not int or own_lack not in range(3)
            or lacks.get(str(seat)) != own_lack):
        return False
    wall = snapshot_wall(state)
    return wall is not None and wall['tiles'] == 55 and wall['meld_tiles'] == 0


class OpeningTrackedCashAdvice(ManualCashAdvice):
    def enrich(self, body, response):
        state, plan = body.get('state') or {}, body.get('manual_plan') or {}
        scope, generation, seat = plan.get('scope_id'), plan.get('generation'), state.get('my_index')
        available = set(body.get('available') or ())
        if not (isinstance(scope, str) and scope and type(generation) is int
                and type(seat) is int and seat in range(4)):
            return super().enrich(body, response)
        progress = sum(len(history or ()) for history in (state.get('discards') or {}).values())
        opening = (progress == 0 and not state.get('game_over') and not state.get('won_players')
                   and (OPENING & available or verified_first_discard(state, available, seat)))
        key = hashlib.sha256(json.dumps([body.get('device_id'), scope, seat,
                                        bool(body.get('diagnostic'))]).encode()).hexdigest()
        settings = json.dumps([
            body.get('room'), state.get('room_options'), plan.get('mode'), plan.get('suit'),
            {name:body.get(name) for name in CONTROLS if name!='manual_plan'},
        ], sort_keys=True)
        with self.lock:
            entry = self.hands.get(key)
            if (entry and generation > entry['generation'] and progress >= entry['progress']
                    and entry['started'] and not entry['finished'] and entry['offer'] is None
                    and not entry.get('win_prompt_seen') and settings == entry.get('opening_settings')):
                # Pause/resume can invalidate pending inputs without changing the hand or strategy.
                entry['generation'] = generation
            if opening:
                if entry is None:
                    entry = dict(started=True, generation=generation, progress=0,
                                 offer=None, advice=None, finished=False)
                    self.hands[key] = entry
                    if len(self.hands) > 256:
                        self.hands.popitem(last=False)
                if entry['progress'] == 0 and entry['generation'] == generation and not entry['finished']:
                    entry['started'] = True
                    entry.setdefault('opening_settings', settings)
            result = super().enrich(body, response)
            entry = self.hands.get(key)
            if (entry and generation == entry['generation'] and progress >= entry['progress']
                    and WIN_PROMPT & available):
                entry['win_prompt_seen'] = True
            return result

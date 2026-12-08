"""Offline teacher matching the latest recorded friend-room controls.

This is not a live UI setting change or an automatic Hu confirmation.
"""
import copy
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('_recorded_profile_frozen_native',ROOT/'diagnostics/20261117-terminal-return/collect_targets.py')
N=importlib.util.module_from_spec(s);s.loader.exec_module(N)
PROFILE='recorded-friend-auto-level1-20261117-v1'
CONTROLS=dict(copy.deepcopy(N.CONTROLS),big_hand={'level':1,'step_penalty':.6,'min_draws':6})


class RecordedNativePolicy(N.NativePolicy):
    def __call__(self,obs,legal):
        body=dict(copy.deepcopy(CONTROLS),state=N._canonical_state(obs),available=obs['available'],
                  room=obs.get('room'),diagnostic=True)
        self.p.stdin.write(json.dumps(body)+'\n');self.p.stdin.flush()
        line=self.p.stdout.readline()
        if not line:raise ValueError('recorded-profile teacher stopped')
        reply=json.loads(line)
        if 'error' in reply:raise ValueError(reply['error'])
        self.last_response=reply['response']
        return N.map_live_action(reply['response'],legal)

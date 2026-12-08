"""Narrow room-scoring overrides bound to observed native rule packets."""
import hashlib
import json

PROFILE='friend-178644-native-20261116-clear16-v1'
RULES_SHA256='3d3dd773bdece9c08e8d28898d98d05a18c4a96820e4febd8c12913eac3cc28f'
KEY='_verified_room_scoring_profile'

def fingerprint(options):
    return hashlib.sha256(json.dumps(options,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def bind(body):
    state=body.get('state')
    if not isinstance(state,dict):return body
    matches=str(body.get('room'))=='178644' and fingerprint(state.get('room_options') or {})==RULES_SHA256
    if not matches and KEY not in state:return body
    result=dict(state);result.pop(KEY,None)
    if matches:result[KEY]=PROFILE
    return dict(body,state=result)

def clear_multiplier(state):
    if state.get(KEY)==PROFILE and fingerprint(state.get('room_options') or {})==RULES_SHA256:return 16
    return None

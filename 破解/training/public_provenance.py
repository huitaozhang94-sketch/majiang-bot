"""Bind explicit clearance evidence to exact frozen public inputs.

This helper never grants global history trust. It removes caller-supplied
trust flags and grants only catalog seats after identity, source and both
canonical public hashes match. All source paths are confined to the audit root.
"""
from dataclasses import dataclass
import copy
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re

from . import real_case_curriculum as C

SCHEMA='current-hand-discard-provenance-gates-v1'
TRUST_FIELDS={'discard_history_current_hand_verified','discard_history_verified_seats'}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _path(audit_root,name):
    if not isinstance(name,str) or not name or Path(name).is_absolute() or PureWindowsPath(name).drive:
        raise ValueError('invalid source path')
    candidate=(audit_root/name).resolve()
    if not candidate.is_relative_to(audit_root) or candidate==audit_root:
        raise ValueError('source path escapes audit root')
    return candidate


def _source_ref(value,sources,entry,with_time=True):
    if (not isinstance(value,dict) or value.get('snapshot') not in sources
            or type(value.get('line')) is not int or value['line']<1):
        raise ValueError('missing source evidence reference')
    if with_time and (not isinstance(value.get('time'),str) or len(value['time'])!=19 or value['time']>entry['time']):
        raise ValueError('missing or future evidence timestamp')


def _validate_entry(entry,sources):
    if not isinstance(entry,dict) or not all(isinstance(entry.get(k),str) and entry[k] for k in ('case_id','hand_id','time')):
        raise ValueError('invalid evidence identity')
    _source_ref(entry.get('source'),sources,entry,with_time=False)
    for key in ('observation_sha256','public_sha256'):
        if not re.fullmatch('[a-f0-9]{64}',str(entry.get(key,''))):raise ValueError('missing public hash evidence')
    seats=entry.get('verified_seats',entry.get('trusted_seats'))
    if (not isinstance(seats,list) or any(type(p) is not int or not 0<=p<4 for p in seats)
            or len(set(seats))!=len(seats) or entry.get('trusted_seats',seats)!=seats or entry.get('hero') in seats):
        raise ValueError('invalid verified seat evidence')
    if not seats:return
    if entry.get('start_missing') is not False or entry.get('restart_before_root') or len(entry.get('native_process_ids',[]))!=1:
        raise ValueError('missing stable current-hand boundary evidence')
    _source_ref(entry.get('native_GameStart'),sources,entry)
    proofs=entry.get('seats',[])
    for player in seats:
        matches=[p for p in proofs if p.get('seat')==player]
        if len(matches)!=1:raise ValueError('missing unique seat evidence')
        proof=matches[0]
        if any(proof.get(k) is not True for k in ('history_current_hand_verified','cleared_lack_suit_verified',
                                                 'public_history_prefix_monotone','public_history_native_prefix_match','stable13_equivalent_verified')):
            raise ValueError('unverified history/phase evidence')
        lack=proof.get('confirmed_lack_suit'); evidence=proof.get('non_lack_discard_evidence')
        if (lack not in (0,1,2) or not isinstance(evidence,dict) or type(evidence.get('tile')) is not int
                or not 0<=evidence['tile']<27 or evidence['tile']//9==lack
                or type(evidence.get('history_index')) is not int or evidence['history_index']<0):
            raise ValueError('missing non-lack discard evidence')
        _source_ref(evidence.get('native_discard_source'),sources,entry)
        dq=proof.get('native_dingque_evidence')
        if not isinstance(dq,list) or not dq or any(d.get('suit')!=lack for d in dq):raise ValueError('missing stable dingque evidence')
        for d in dq:_source_ref(d.get('source'),sources,entry)
        melds=proof.get('meld_count'); expected=proof.get('expected_concealed_count')
        if type(melds) is not int or not 0<=melds<=4 or expected!=13-3*melds:raise ValueError('invalid stable13 evidence')
        frames=proof.get('count_frames')
        if not isinstance(frames,list) or not frames:raise ValueError('missing native count evidence')
        for frame in frames:
            _source_ref(frame.get('source'),sources,entry);_source_ref(frame.get('root_state_anchor'),sources,entry)
            if (frame.get('root_own_hand_matches') is not True or frame.get('intervening_phase_events')!=[]
                    or not 0<frame['root_state_anchor']['line']-frame['source']['line']<=20
                    or C._seat(frame.get('sizes'),player,None)!=expected):
                raise ValueError('missing phase-bound root evidence')


@dataclass(frozen=True)
class ProvenanceCatalog:
    path: Path
    audit_root: Path
    data: dict
    file_sha256: str
    content_sha256: str

    def verify_sources(self):
        sources=self.data.get('source_sha256')
        if not isinstance(sources,dict) or not sources:raise ValueError('missing source hash map')
        # Resolve every path before any file read, including a path maliciously
        # added after legitimate entries. Symlinks cannot escape the root.
        resolved={name:_path(self.audit_root,name) for name in sources}
        for name,path in resolved.items():
            expected=sources[name]
            if not re.fullmatch('[a-f0-9]{64}',str(expected)) or not path.is_file() or _sha(path)!=expected:
                raise ValueError('source hash mismatch: '+name)


def load_catalog(catalog_path,audit_root=None):
    """Read and verify a complete provenance catalog, rejecting path escapes."""
    path=Path(catalog_path).resolve(); root=Path(audit_root or C.DEFAULT_DATA).resolve()
    data=json.loads(path.read_text(encoding='utf8'))
    if data.get('schema')!=SCHEMA or not isinstance(data.get('cases'),list):raise ValueError('unsupported provenance catalog')
    result=ProvenanceCatalog(path,root,data,_sha(path),C._digest(data))
    result.verify_sources()
    ids=set()
    for entry in data['cases']:
        _validate_entry(entry,data['source_sha256'])
        if entry['case_id'] in ids:raise ValueError('duplicate provenance case')
        ids.add(entry['case_id'])
    return result


def apply_verified_clearance(case,catalog):
    """Return (independent enriched case, binding metadata); never mutate input.

    A known but unproven case returns an empty seat grant with an explicit
    unverified status. Unknown/stale/changed cases or malformed evidence reject.
    Caller trust flags are ignored for hashing and removed before seat grants.
    """
    bound_catalog=catalog if isinstance(catalog,ProvenanceCatalog) else load_catalog(catalog)
    if (_sha(bound_catalog.path)!=bound_catalog.file_sha256
            or C._digest(bound_catalog.data)!=bound_catalog.content_sha256):
        raise ValueError('stale or mutated provenance catalog')
    bound_catalog.verify_sources()
    entries=[r for r in bound_catalog.data['cases'] if r['case_id']==case.get('case_id')]
    if len(entries)!=1:raise ValueError('unknown provenance case_id')
    entry=entries[0]
    if case.get('hand_id')!=entry['hand_id']:raise ValueError('provenance hand_id mismatch')
    if case.get('source')!=entry['source']:raise ValueError('provenance source snapshot/line mismatch')
    observation={k:copy.deepcopy(case['observation'][k]) for k in C.PUBLIC_FIELDS if k in case['observation'] and k not in TRUST_FIELDS}
    observation_sha=C._digest(observation);public_sha=C.public_input_sha(case)
    if observation_sha!=entry['observation_sha256'] or public_sha!=entry['public_sha256']:
        raise ValueError('provenance public observation or available-menu hash mismatch')
    _validate_entry(entry,bound_catalog.data['source_sha256'])
    seats=list(entry.get('verified_seats',entry.get('trusted_seats',[])))
    for player in seats:
        proof=next(p for p in entry['seats'] if p['seat']==player)
        lack=C._seat(observation.get('dingque_suits'),player,None)
        evidence=proof['non_lack_discard_evidence'];history=C._seat(observation.get('discards'),player,[])
        if (lack!=proof['confirmed_lack_suit'] or evidence['history_index']>=len(history)
                or C._tile(history[evidence['history_index']])!=evidence['tile']):raise ValueError('discard evidence does not match bound public history')
        expected=13-3*len(C._seat(observation.get('opponent_melds'),player,[]))
        if proof['expected_concealed_count']!=expected or not any(
                f['remaining']==observation.get('remaining_tiles') and C._seat(f['sizes'],observation['my_index'],None)==len(observation['hand'])
                for f in proof['count_frames']):raise ValueError('count evidence does not match bound root phase')
    enriched=copy.deepcopy(case)
    for flag in TRUST_FIELDS:enriched['observation'].pop(flag,None)
    enriched['observation'].update(discard_history_current_hand_verified=False,discard_history_verified_seats=seats)
    meta={'case_id':entry['case_id'],'hand_id':entry['hand_id'],'verified_seats':seats,
          'status':'verified_seat_subset' if seats else 'unverified_no_clearance_evidence',
          'public_sha256':public_sha,'observation_sha256':observation_sha,
          'catalog_sha256':bound_catalog.file_sha256,'catalog_path':str(bound_catalog.path),
          'source_sha256':copy.deepcopy(bound_catalog.data['source_sha256']),
          'global_bool_promoted':False,'caller_trust_flags_ignored':True,
          'scope':'only listed provenance-verified seats; no global history or hidden-hand reconstruction claim'}
    return enriched,meta

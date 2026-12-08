"""Provenance grants must bind public state, menu, source and exact seats."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from training import public_provenance as P
from training import real_case_curriculum as C


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf8')


@pytest.fixture
def packet(tmp_path):
    audit=tmp_path/'audit';audit.mkdir();(audit/'source_snapshots').mkdir()
    sources={'audit.json':'{}','source_snapshots/decide.jsonl':'{}\n','source_snapshots/native.log':'native frozen\n'}
    for name,text in sources.items():(audit/name).write_text(text,encoding='utf8')
    case={'case_id':'case-a','hand_id':'hand-a','source':{'snapshot':'source_snapshots/decide.jsonl','line':1},
          'observation':{'my_index':0,'hand':[{'suit':0,'rank':1}],'discards':{'1':[{'suit':0,'rank':2}]},
                         'opponent_melds':{},'dingque_suits':{'0':2,'1':2,'2':1,'3':0},
                         'remaining_tiles':40,'is_my_turn':True},'available':['discard']}
    stamp='2026-11-13 20:00:00'
    ref=lambda line:{'snapshot':'source_snapshots/native.log','line':line,'time':stamp}
    seat={'seat':1,'confirmed_lack_suit':2,'history_current_hand_verified':True,'cleared_lack_suit_verified':True,
          'public_history_prefix_monotone':True,'public_history_native_prefix_match':True,
          'stable13_equivalent_verified':True,'expected_concealed_count':13,'meld_count':0,
          'non_lack_discard_evidence':{'tile':1,'history_index':0,'native_discard_source':ref(2)},
          'native_dingque_evidence':[{'suit':2,'source':ref(1)}],
          'count_frames':[{'sizes':{'0':1,'1':13},'remaining':40,'source':ref(3),'root_state_anchor':ref(4),
                           'root_own_hand_matches':True,'intervening_phase_events':[]}]}
    entry={'case_id':'case-a','hand_id':'hand-a','source':case['source'],'time':stamp,'hero':0,
           'observation_sha256':C._digest(case['observation']),'public_sha256':C.public_input_sha(case),
           'native_GameStart':ref(1),'start_missing':False,'native_process_ids':[10],'restart_before_root':[],
           'trusted_seats':[1],'verified_seats':[1],'seats':[seat]}
    catalog={'schema':'current-hand-discard-provenance-gates-v1','cases':[entry],
             'source_sha256':{name:hashlib.sha256((audit/name).read_bytes()).hexdigest() for name in sources}}
    path=tmp_path/'catalog.json';write(path,catalog)
    return case,catalog,path,audit


def test_binding_clears_caller_flags_and_grants_only_catalog_seat_without_mutation(packet):
    case,_,path,audit=packet
    case['observation'].update(discard_history_current_hand_verified=True,discard_history_verified_seats=[2,3])
    original=copy.deepcopy(case)
    bound,meta=P.apply_verified_clearance(case,P.load_catalog(path,audit_root=audit))
    assert case==original
    assert bound['observation']['discard_history_current_hand_verified'] is False
    assert bound['observation']['discard_history_verified_seats']==[1]
    assert meta['verified_seats']==[1] and meta['status']=='verified_seat_subset'


@pytest.mark.parametrize('change',['hand','available','case_id','hand_id','source'])
def test_same_identity_cannot_reuse_proof_after_any_bound_input_changes(packet,change):
    case,_,path,audit=packet;case=copy.deepcopy(case)
    if change=='hand':case['observation']['hand'][0]['rank']=2
    elif change=='available':case['available']=['hu','pass']
    elif change=='source':case['source']['line']=2
    else:case[change]='different'
    with pytest.raises(ValueError):P.apply_verified_clearance(case,P.load_catalog(path,audit_root=audit))


def test_loaded_catalog_rechecks_sources_and_rejects_stale_bytes(packet):
    case,_,path,audit=packet;loaded=P.load_catalog(path,audit_root=audit)
    (audit/'source_snapshots/native.log').write_text('changed',encoding='utf8')
    with pytest.raises(ValueError,match='source.*hash'):P.apply_verified_clearance(case,loaded)


@pytest.mark.parametrize('bad_path',['../outside.log','C:/outside.log'])
def test_catalog_never_reads_source_paths_outside_explicit_audit_root(packet,bad_path):
    _,catalog,path,audit=packet;catalog['source_sha256'][bad_path]='0'*64;write(path,catalog)
    with pytest.raises(ValueError,match='source.*path'):P.load_catalog(path,audit_root=audit)


def test_claimed_seat_without_native_clearance_evidence_is_rejected(packet):
    _,catalog,path,audit=packet;catalog['cases'][0]['seats'][0]['non_lack_discard_evidence']=None;write(path,catalog)
    with pytest.raises(ValueError,match='evidence'):P.load_catalog(path,audit_root=audit)


def test_known_unverified_root_is_explicitly_unverified_not_all_trusted(packet):
    case,catalog,path,audit=packet
    catalog['cases'][0].update(verified_seats=[],trusted_seats=[]);write(path,catalog)
    bound,meta=P.apply_verified_clearance(case,P.load_catalog(path,audit_root=audit))
    assert bound['observation']['discard_history_verified_seats']==[]
    assert bound['observation']['discard_history_current_hand_verified'] is False
    assert meta['status']=='unverified_no_clearance_evidence'


def test_real_frozen_catalog_binds_canonical_public_state_and_only_proven_seats():
    root=Path(__file__).resolve().parents[1]
    path=root/'diagnostics/20261114-real-case/discard-provenance-v1/discard_history_current_hand_verified.json'
    loaded=P.load_catalog(path);case=next(c for c in C.load_cases() if c['case_id']=='ed842ee861bade6b0bb6')
    bound,meta=P.apply_verified_clearance(case,loaded)
    assert meta['public_sha256']==C.public_input_sha(case)
    assert meta['observation_sha256']==C._digest(case['observation'])
    assert bound['observation']['discard_history_verified_seats']==[3]
    assert bound['observation']['discard_history_current_hand_verified'] is False

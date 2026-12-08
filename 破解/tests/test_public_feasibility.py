import copy
import importlib
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
import defense as D
import infer as I
import strategy_value as S


def tile(rank): return {'suit':2,'rank':rank}


def example():
    return {'my_index':0,'hand':[tile(5)],'melds':[], 'opponent_melds':{},
            'river':[tile(4)]*4+[tile(5)]*3+[tile(6)]*4,
            'discards':{'1':[tile(4)]*4,'2':[tile(5)]*3,'3':[tile(6)]*4},
            'dingque_suits':{'1':1,'2':1,'3':0},'remaining_tiles':20}


def test_users_complete_456_example_cannot_complete_any_opponent_hand():
    state=example();saved=copy.deepcopy(state)
    assert D.danger_table(state,0,candidates=[22])[22]==0
    assert I.deal_in_risk(state,0,candidates=[22])[22]==0
    assert state==saved


def test_one_missing_five_can_still_complete_a_pair():
    state=example();state['river'].remove(tile(5))
    assert D.danger_table(state,0,candidates=[22])[22]>0
    assert I.deal_in_risk(state,0,candidates=[22])[22]>0


def test_last_five_still_can_complete_567_when_six_is_not_exhausted():
    state=example();state['river'].remove(tile(6))
    assert D.danger_table(state,0,candidates=[22])[22]>0
    assert I.deal_in_risk(state,0,candidates=[22])[22]>0


def test_contradictory_physical_inventory_does_not_certify_zero_risk():
    state=example();state['river'].append(tile(5))
    assert D.danger_table(state,0,candidates=[22])[22]>0
    assert I.deal_in_risk(state,0,candidates=[22])[22]>0


def test_history_without_unclaimed_river_is_not_a_hard_exclusion():
    state=example();state.pop('river')
    assert D.danger_table(state,0,candidates=[22])[22]>0


def test_candidate_must_actually_be_available_in_our_hand():
    state=example();state['hand']=[]
    assert D.danger_table(state,0,candidates=[22])[22]>0


def test_proof_overrides_a_stale_nonzero_inferred_profile():
    state=example()
    profiles={seat:{'waits':[(22,.9)]} for seat in (1,2,3)}
    assert S.loss_pressure(state,0,[22],profiles)[0][22]==0


def test_explanation_exports_proof_without_claiming_unknown_tiles():
    profiles=I.threat_summary(example(),0)['profiles']
    assert profiles and all(p['ron_structures']['22']['can_ron'] is False for p in profiles.values())

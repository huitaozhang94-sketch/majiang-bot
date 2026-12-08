import copy
import hashlib
import importlib.util
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('_test_recorded_strict_audit',ROOT/'diagnostics/20261117-recorded-profile/audit_v2.py')
A=importlib.util.module_from_spec(s);s.loader.exec_module(A)


def root():
    pool=[{'type':'peng','tile':0},{'type':'guo'}];worlds=[]
    for rep in range(3):
        world=str(rep)*64;labels=[]
        for action in pool:
            labels.append({'action':action,'label_semantics':A.C.N.LABEL,'root_world_sha256':world,
                'future_net':0,'root_score':5,'terminal_score':5,'future_by_reason':{},'future_income':0,'future_payout':0,
                'future_income_by_reason':{},'future_payout_by_reason':{},'hu_after_root':0,'dealin_after_root':0,
                'ledger_conserved':True,'historical_kong_liabilities_verified':True,'prior_receipts_counted_as_future_income':False,
                'action_sha256':'d'*64})
        seed=int.from_bytes(hashlib.sha256(f'830000:4:{rep}:recorded-profile-v1'.encode()).digest()[:8],'big')
        worlds.append({'rep':rep,'sampling_seed':None if rep==0 else seed,'world_sha256':world,'labels':labels,'public_state_and_hands_preserved':True})
    return {'kind':'meld_response','readiness':'response','step':4,'actor':0,'baseline_action':pool[0],
        'pool':pool,'observation':{'legal_actions':pool,'state':{'my_index':0,'scores':[5,-5,0,0]}},'worlds':worlds,
        'averages':[{'action':a,'mean_future_net':0.,'sample_variance_future_net':0.,'hu_frequency':0.,'dealin_frequency':0.,'sample_count':3} for a in pool],
        'baseline_factual_trajectory_reproduced':True,'factual_suffix_sha256':'d'*64,'factual_hero_terminal_score':5}


def test_valid_three_world_root_is_accepted():A.validate_root(root(),830000,5)


@pytest.mark.parametrize('change',['duplicate_mean','wrong_variance','wrong_sample_count','duplicate_world','nonbinary_event','wrong_sunk_score','wrong_reason_totals'])
def test_old_weak_audit_mutations_are_rejected(change):
    r=root()
    if change=='duplicate_mean':r['averages'][1]=copy.deepcopy(r['averages'][0])
    if change=='wrong_variance':r['averages'][0]['sample_variance_future_net']=999.
    if change=='wrong_sample_count':r['averages'][0]['sample_count']=1
    if change=='duplicate_world':r['worlds']=[copy.deepcopy(r['worlds'][0]) for _ in range(3)]
    if change=='nonbinary_event':
        r['worlds'][0]['labels'][0]['hu_after_root']=7;r['averages'][0]['hu_frequency']=7/3
    if change=='wrong_sunk_score':
        label=r['worlds'][0]['labels'][1];label.update(root_score=6,future_net=-1,future_payout=1,future_by_reason={'hu':-1},future_payout_by_reason={'hu':1})
        r['averages'][1].update(mean_future_net=-1/3,sample_variance_future_net=1/3)
    if change=='wrong_reason_totals':
        label=r['worlds'][0]['labels'][1];label.update(future_income=1,future_payout=1,future_income_by_reason={'hu':1},future_payout_by_reason={'kong':1})
    with pytest.raises(ValueError):A.validate_root(r,830000,5)

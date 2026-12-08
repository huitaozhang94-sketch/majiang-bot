import copy
import pytest
from training.payout_labels import public_observation
from training.terminal_targets import LABEL
from training.full_action_model import pool_digest
from test_full_action_targets import physical_root


def samples():
    from training.joint_action_features import features
    out=[]
    for name,env in [('n',physical_root([1,1,2,3,4,6,7,12,13,14,15,16,16,16])),
        ('r',physical_root([0,0,0,1,2,3,4,5,6,9,10,11,12],stage='hu_response',offered=12))]:
        pool=env.legal_actions();obs=public_observation(env)
        for i,action in enumerate(pool):
            out.append({'hand_id':'one-game','root_id':name,'kind':'ron_offer' if name=='r' else 'discard_ev',
                'action':action,'baseline':i==0,'pool_size':len(pool),'pool_sha256':pool_digest(pool),
                'label_semantics':LABEL,'x':features(obs,action),'y':i-3,'hu_after_root':1,'dealin_after_root':0})
    return out


def test_joint_model_preserves_both_baselines_and_paired_cash_offset_invariance():
    from training import joint_baseline_residual as R
    rows=samples();a=R.fit(rows,l2=10.);_,_,_,_,_,groups=R.arrays(rows)
    shifted=copy.deepcopy(rows)
    for row in shifted:row['y']+=1000 if row['root_id']=='r' else -2000
    b=R.fit(shifted,l2=10.)
    for idx in groups.values():
        x=[rows[i]['x'] for i in idx];base=next(j for j,i in enumerate(idx) if rows[i]['baseline'])
        sa=R.predict_pool(a,x,baseline_index=base);sb=R.predict_pool(b,x,baseline_index=base)
        assert sa[base]==0 and sb==pytest.approx(sa)
    assert a['production_enabled'] is False


def test_joint_schema_rejects_wrong_kind_and_lost_alternative():
    from training import joint_baseline_residual as R
    rows=samples();bad=copy.deepcopy(rows);bad[-1]['kind']='discard_ev'
    with pytest.raises(ValueError):R.arrays(bad)
    with pytest.raises(ValueError):R.arrays(rows[:-1])
    with pytest.raises(ValueError):R.public_vectors([rows[0]['x'],rows[-1]['x']],0)

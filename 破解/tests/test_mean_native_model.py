import copy
import pytest
import numpy as np
from training import mean_native_model as M
from training.full_action_model import pool_digest


def rows():
    pool=[{'type':'peng','tile':0},{'type':'guo'}];out=[]
    for j in range(3):
        for i,a in enumerate(pool):
            x=[1.,1.,0.]+[0.]*(len(M.R.PUBLIC_NAMES)-3)
            x[M.R.PUBLIC_NAMES.index('nonwin_action_guo')]=float(i==1)
            out.append({'hand_id':str(j),'root_id':str(j)+'r','kind':'meld_response','action':a,'baseline':i==0,
                'pool_size':2,'pool_sha256':pool_digest(pool),'label_semantics':M.LABEL,'x':x,
                'world_ids':['a'*64,'b'*64,'c'*64],
                'world_cash':[0,1,2] if i==0 else [2,3,4],
                'world_hu':[0,1,0] if i==0 else [1,1,0],
                'world_fire':[1,0,0] if i==0 else [0,0,0]})
    return out


def test_fractional_events_and_exact_native_anchor_survive_fit():
    data=rows();x,target,w,g=M.arrays(data)
    assert np.allclose(target[1],[2.,1/3,-1/3])
    assert np.all(target[::2]==0) and np.all(w[::2]==0)
    model=M.fit(data,l2=10.)
    scores=M.predict_pool(model,[r['x'] for r in data[:2]],baseline_index=0)
    assert all(h[0]==0 for h in scores)
    assert scores[0][1]>0 and scores[1][1]>0 and scores[2][1]<0


def test_pairing_rejects_different_world_order_for_candidate():
    data=rows();data[1]['world_ids'].reverse()
    with pytest.raises(ValueError,match='paired worlds'):M.arrays(data)


def test_averaged_targets_cannot_enter_with_single_continuation_semantics():
    data=rows();data[0]['label_semantics']='complete_native_continuation_future_cash_v1'
    with pytest.raises(ValueError,match='repeated complete labels'):M.arrays(data)


def test_missing_world_never_becomes_zero_return():
    data=rows();data[1]['world_cash'].pop()
    with pytest.raises(ValueError,match='repeated complete labels'):M.arrays(data)


def test_advice_utility_can_compare_pass_for_value_and_rejects_large_fire_cost():
    assert M.choose([[0.,16.],[0.,-.1],[0.,0.]],baseline_index=0,mode='utility16_32')==1
    assert M.choose([[0.,10.],[0.,0.],[0.,.8]],baseline_index=0,mode='utility16_32')==0
    assert M.choose([[0.,16.],[0.,-.1],[0.,0.]],baseline_index=0,mode='guard')==0


def test_evaluation_keeps_native_when_public_progress_vetoes_the_only_change():
    data=rows();model=M.fit(data,l2=100.)
    _,outcomes=M.evaluate(data,model,allowed_kinds=['meld_response'],mode='guard',veto_roots={(str(i),str(i)+'r') for i in range(3)})
    assert all(value==[0.,0.,2.,0.,0.] for value in outcomes.values())

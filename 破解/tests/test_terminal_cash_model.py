"""Future cash channels must reconcile and respect a winner's actual exit."""
import copy
import pytest
from training.terminal_features import FEATURE_NAMES as N
from training.terminal_targets import LABEL


def rows():
    result=[]
    for h in range(12):
        for accept in (True,False):
            x=[1.]+[0.]*(len(N)-1)
            for name,v in {'context_interaction_bias':1.,'context_active_opponents_div3':2/3,
                'context_offer_known_pattern_div32':.25,'context_cap32_known':1.,
                'ready_mean_pattern_div32':.25,'ready_mean_capped_selfdraw_div32':.5,
                'ready_pool_wait_fraction':.1,'ron_sign_context_interaction_bias':1. if accept else -1.}.items():
                x[N.index(name)]=v
            cash={'own_ron':8. if accept else 0.,'own_zimo':0. if accept else 16.,
                  'other_income':2.,'outlay':0. if accept else 4.}
            result.append({'hand_id':str(h),'root_id':str(h),'kind':'ron_offer',
                'action':{'type':'hu' if accept else 'guo'},'baseline':accept,'x':x,
                'cash':cash,'y':cash['own_ron']+cash['own_zimo']+cash['other_income']-cash['outlay'],
                'label_semantics':LABEL})
    return result


def test_cash_channels_keep_other_receipts_after_accepting_ron():
    from training import terminal_cash_model as M
    data=rows();before=copy.deepcopy(data);model=M.fit(data,l2=10.)
    values=M.predict_components(model,[r['x'] for r in data[:2]])
    assert values[0]['own_ron']>=8 and values[0]['own_zimo']==values[0]['outlay']==0
    assert values[0]['other_income']>1.9
    assert values[1]['own_zimo']>values[1]['outlay']>0
    score=M.predict_pool(model,[r['x'] for r in data[:2]])
    assert score[1]>score[0] and sum(score)==pytest.approx(0)
    assert model['production_enabled'] is False and data==before


def test_cash_training_rejects_broken_ledger_and_impossible_post_win_outlay():
    from training import terminal_cash_model as M
    data=rows();data[0]['cash']['other_income']+=1
    with pytest.raises(ValueError,match='reconcile'):M.fit(data)
    data=rows();data[0]['cash']['outlay']=1;data[0]['y']-=1
    with pytest.raises(ValueError,match='accepted'):M.fit(data)


def test_cash_prediction_is_public_and_rejects_incompatible_weights():
    from training import terminal_cash_model as M
    data=rows();model=M.fit(data)
    values=M.predict_components(model,[r['x'] for r in data[:2]])
    assert all(0<=v['own_ron']<=32 and 0<=v['own_zimo']<=64 for v in values)
    model['heads']['own_ron']['weights'][0]=float('nan')
    with pytest.raises(ValueError):M.predict_pool(model,[r['x'] for r in data[:2]])


def test_zero_income_channel_stays_exactly_zero():
    from training import terminal_cash_model as M
    data=rows()
    for r in data:r['y']-=r['cash']['other_income'];r['cash']['other_income']=0.
    model=M.fit(data)
    assert all(v['other_income']==0 for v in M.predict_components(model,[r['x'] for r in data[:2]]))

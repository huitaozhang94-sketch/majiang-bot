"""Within-root return comparisons must not learn arbitrary sunk-score offsets."""
import copy
import pytest
from training.terminal_features import FEATURE_NAMES
from training.terminal_targets import LABEL


def cohort():
    rows=[]
    for h in range(12):
        for root in range(3):
            for action in range(3):
                x=[1.]+[0.]*(len(FEATURE_NAMES)-1);x[1]=action/2;x[2]=root/3
                rows.append({'hand_id':str(h),'root_id':f'{h}-{root}','kind':'ready_discard',
                    'action':{'type':'discard','tile':action},'baseline':action==0,'x':x,
                    'y':h*5+root*11+20*x[1],'label_semantics':LABEL})
    return rows


def test_fit_learns_relative_net_and_is_invariant_to_root_constant_cash():
    from training import terminal_return_model as R
    rows=cohort();saved=copy.deepcopy(rows);a=R.fit(rows)
    shifted=copy.deepcopy(rows)
    for r in shifted:r['y']+=123+int(r['hand_id'])
    b=R.fit(shifted)
    p=R.predict_pool(a,[r['x'] for r in rows[:3]])
    q=R.predict_pool(b,[r['x'] for r in rows[:3]])
    assert p[2]>p[1]>p[0] and abs(sum(p))<1e-10
    assert p==pytest.approx(q,abs=1e-10)
    assert rows==saved and a['production_enabled'] is False
    assert R.metrics(rows,a)['centered_mse']<R.metrics(rows,a)['zero_advantage_mse']


@pytest.mark.parametrize('field,value',[('y',float('nan')),('x',[1.]),('baseline','yes'),('label_semantics','immediate_payout')])
def test_invalid_or_incompatible_target_data_is_rejected(field,value):
    from training import terminal_return_model as R
    rows=cohort();rows[0][field]=value
    with pytest.raises(ValueError):R.fit(rows)


def test_duplicate_actions_or_nonunique_baseline_do_not_reweight_a_root():
    from training import terminal_return_model as R
    rows=cohort();rows.append(copy.deepcopy(rows[0]))
    with pytest.raises(ValueError):R.fit(rows)
    rows=cohort();rows[1]['baseline']=True
    with pytest.raises(ValueError):R.fit(rows)

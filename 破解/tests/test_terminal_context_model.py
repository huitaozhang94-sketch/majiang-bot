"""Conditional action values need interactions after removing root constants."""
import copy
import pytest
from training.terminal_features import FEATURE_NAMES
from training.terminal_targets import LABEL


def conditional_rows():
    rows=[];risk=FEATURE_NAMES.index('discard_risk_surface');tempo=FEATURE_NAMES.index('context_remaining_div55')
    for hand in range(16):
        for long in (0,1):
            for action in (0,1):
                x=[1.]+[0.]*(len(FEATURE_NAMES)-1);x[risk]=action;x[tempo]=long
                rows.append({'hand_id':str(hand),'root_id':f'{hand}-{long}','kind':'ready_discard',
                    'action':{'type':'discard','tile':action},'baseline':action==0,'x':x,
                    'y':hand*10+(2*long-1)*action*10,'label_semantics':LABEL})
    return rows


def test_context_model_can_reverse_preferences_with_public_tempo():
    from training import terminal_context_model as M
    rows=conditional_rows();before=copy.deepcopy(rows);model=M.fit(rows,l2=1.)
    short=M.predict_pool(model,[r['x'] for r in rows[:2]])
    long=M.predict_pool(model,[r['x'] for r in rows[2:4]])
    assert short[0]>short[1] and long[1]>long[0]
    assert abs(sum(short))<1e-10 and rows==before
    assert model['production_enabled'] is False


def test_context_model_preserves_root_cash_offset_invariance():
    from training import terminal_context_model as M
    rows=conditional_rows();a=M.fit(rows,l2=10.)
    for r in rows:r['y']+=1000+int(r['hand_id'])
    b=M.fit(rows,l2=10.)
    assert M.predict_pool(a,[r['x'] for r in rows[:2]])==pytest.approx(M.predict_pool(b,[r['x'] for r in rows[:2]]))


def test_context_prediction_rejects_incompatible_or_nonfinite_models():
    from training import terminal_context_model as M
    rows=conditional_rows();model=M.fit(rows);model['weights'][0]=float('nan')
    with pytest.raises(ValueError):M.predict_pool(model,[r['x'] for r in rows[:2]])

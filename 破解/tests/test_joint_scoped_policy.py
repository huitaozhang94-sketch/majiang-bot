import numpy as np
from test_joint_multiobjective import event_rows


def test_disabled_scope_preserves_every_native_root_with_positive_predictions():
    from training import joint_multiobjective as M,joint_scoped_policy as S
    rows=event_rows();model=M.fit(rows,l2=10.)
    _,hands=S.evaluate(rows,model,hu_value=0.,fire_value=0.,allowed_kinds=())
    assert all(value[0]==value[1]==value[3]==value[4]==0 for value in hands.values())


def test_nonwin_scope_can_never_change_a_ron_decision():
    from training import joint_scoped_policy as S
    heads=[[0.,100.],[0.,0.],[0.,0.]]
    assert S.select_index(heads,baseline_index=0,kind='ron_offer',allowed_kinds=S.SCOPES['nonwin'],hu_value=0.,fire_value=0.)==0
    assert S.select_index(heads,baseline_index=0,kind='discard_ev',allowed_kinds=S.SCOPES['nonwin'],hu_value=0.,fire_value=0.)==1

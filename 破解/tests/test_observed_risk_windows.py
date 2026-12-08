from training import observed_risk as R

def root():return {'kind':'discard','own':True,'hand_id':'h1','actor':0,'tile':4,'seq':1,'public':{'x':[.2]*20}}

def test_observed_ron_is_not_a_hidden_can_ron_label():
    rows,rejected=R.label_windows([root(),{'kind':'draw','seq':2}])
    assert not rejected and rows[0]['y']==0 and rows[0]['gross_ron_loss']==0
    assert rows[0]['label_semantics']=='observed_ron_given_executed_discard'

def test_multi_ron_packet_and_repeated_prints_do_not_double_count_loss():
    hu={'kind':'hu','seq':2,'packet_id':'p1','provider':0,'tile':4,'deltas':[-10,2,8,0]}
    rows,rejected=R.label_windows([root(),hu,dict(hu,seq=3),{'kind':'draw','seq':4}])
    assert not rejected and rows[0]['y']==1 and rows[0]['gross_ron_loss']==10

def test_missing_response_window_is_not_a_negative_example():
    rows,rejected=R.label_windows([root(),{'kind':'hand_start','seq':2}])
    assert not rows and rejected[0]['reason']=='response_window_incomplete'

def test_mismatched_ron_is_rejected_instead_of_attached_to_old_discard():
    rows,rejected=R.label_windows([root(),{'kind':'hu','seq':2,'packet_id':'p','provider':0,'tile':5,'deltas':[-2,2,0,0]}, {'kind':'draw','seq':3}])
    assert not rows and rejected

def test_label_outcomes_do_not_modify_public_features():
    event=root();before=list(event['public']['x'])
    rows,_=R.label_windows([event,{'kind':'end','seq':2}])
    assert event['public']['x']==before==rows[0]['x']
    assert set(R.model_input(rows[0]))=={.2}

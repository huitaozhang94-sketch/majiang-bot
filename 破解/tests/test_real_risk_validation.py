import pytest
from training import real_risk_validation as V

def rows():return [{'hand_id':f'h{i}','x':[1.]+[0.]*19,'y':i%2,'hard_zero':False} for i in range(8)]

def test_whole_hand_chronological_partition_cannot_split_a_hand():
    data=rows()+[dict(rows()[0])]
    p=V.partition(data,train_hands=4,calibration_hands=2)
    groups=[{r['hand_id'] for r in p[k]} for k in ('train','calibration','test')]
    assert not groups[0]&groups[1] and not groups[0]&groups[2] and not groups[1]&groups[2]
    assert groups[0]=={'h0','h1','h2','h3'} and len(p['train'])==5

def test_tiny_good_validation_does_not_certify_real_calibration():
    result=V.release_gate(train_positives=5,test_hands=5,test_positives=3,
        candidate={'brier':.01,'log_loss':.1},baseline={'brier':.02,'log_loss':.2},brier_delta_ci=[-.03,-.001])
    assert not result['passed'] and 'insufficient_real_hands' in result['reasons']

def test_no_brier_improvement_or_interval_crossing_zero_rejects_release():
    result=V.release_gate(train_positives=50,test_hands=40,test_positives=15,
        candidate={'brier':.03,'log_loss':.2},baseline={'brier':.02,'log_loss':.1},brier_delta_ci=[-.02,.03])
    assert not result['passed']

def test_positive_gate_requires_enough_real_data_and_strict_group_evidence():
    result=V.release_gate(train_positives=50,test_hands=40,test_positives=15,
        candidate={'brier':.01,'log_loss':.1},baseline={'brier':.02,'log_loss':.2},brier_delta_ci=[-.02,-.001])
    assert result['passed']

def test_fit_masks_physical_zero_and_never_uses_loss_or_identity_as_features():
    data=rows()+[dict(rows()[0],hard_zero=True,y=0)]
    model=V.fit(data)
    changed=[dict(r,gross_ron_loss=999,room='private',packet_ids=['future']) for r in data]
    assert V.fit(changed)==model
    assert V.predict(model,data)[-1]==0
    assert V.metrics(data,V.predict(model,data))['hands']==8
    assert V.grouped_brier_ci(data,V.predict(model,data),V.predict(model,data,True))==V.grouped_brier_ci(data,V.predict(model,data),V.predict(model,data,True))

def test_positives_cannot_be_masked_as_impossible():
    with pytest.raises(ValueError,match='contradicts'):
        V.fit([dict(rows()[0],hard_zero=True,y=1)]+rows())

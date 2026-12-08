from training import confirmed_ron_context as C


def test_pressure_and_companion_inventory_are_distinct_public_cash_groups():
    a={'budget_ratio_feature':1.5,'future_ron_capacity_feature':1.,'maximum_peer_threat_feature':.2,'sequence_companion_support_feature':.1}
    b=dict(a,maximum_peer_threat_feature=.5)
    config={'granularity':'coarse','context_feature':'peer_pressure'}
    assert C.group(a,config)!=C.group(b,config)
    config['context_feature']='sequence_support'
    assert C.group(a,config)==C.group(b,config)
    assert C.group(a,config)!=C.group(dict(a,sequence_companion_support_feature=.4),config)

import importlib.util
from pathlib import Path


def module():
    p=Path('diagnostics/20261117-confirmed-hu-value/fit.py')
    s=importlib.util.spec_from_file_location('_hu_cash_units',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m


def test_no_ron_hands_stay_in_policy_delta_denominator_and_worlds_are_not_independent_hands():
    t=module();config={'granularity':'coarse','capacity_split':False,'minimum_predicted_gain':0.}
    row={'hand_id':'1','public_features':{'budget_ratio_feature':2.5,'future_ron_capacity_feature':1.},
        'cash_delta':6.,'paired_world_deltas':[12,3,3]}
    values=t.fit([row],config)
    assert values['ratio:2']==6/(1+t.PRIOR)
    outcomes=t.evaluate([row],values,config,['1','2','3','4'])
    assert len(outcomes)==4 and sum(x['cash_delta'] for x in outcomes.values())/len(outcomes)==1.5
    assert outcomes['2']=={'cash_delta':0.,'learned_pass':False,'had_ron':False}

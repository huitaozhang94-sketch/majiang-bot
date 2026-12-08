import pytest
from training import native_route_table as T


def observation():
    tiles=[(0,r) for r in (1,1,2,3)]+[(1,r) for r in (1,1,2,2,3,3,4,5,6,7)]
    return {'state':{'my_index':0,'dingque':2,'hand':[{'suit':s,'rank':r} for s,r in tiles],'melds':[]},'available':['discard'],'room':'178644'}


def test_all_routes_are_cash_scored_without_material_or_hu_rate_veto():
    obs=observation();routes=T.candidate_routes(obs)
    model={'kind':T.KIND,'granularity':'fine','values':{'flush:le6':5.,'flush:ge10':2.,'seven_pairs:4':3.}}
    assert T.choose(obs,model)==routes[1]  # even the four-tile route remains eligible
    model['values']['flush:le6']=-5
    assert T.choose(obs,model)==routes[-1]
    model['values']={}
    assert T.choose(obs,model)==routes[0]
    obs['available']=['hu','guo'];model['values']={'flush:ge10':1000}
    assert T.choose(obs,model)=={'mode':'auto','suit':None}


def test_invalid_cash_is_not_silently_accepted():
    with pytest.raises(ValueError):T.choose(observation(),{'kind':T.KIND,'granularity':'fine','values':{'flush:le6':float('nan')}})

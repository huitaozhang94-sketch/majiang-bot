import copy
import pytest
from training import native_route_features as F


def obs():
    hand=[{'suit':s,'rank':r} for s,rs in [(0,[1,1,2,3,4,5,6]),(1,[1,2,3,4,5,6,7])] for r in rs]
    return {'state':{'my_index':0,'dingque':2,'hand':hand,'melds':[]},'available':['discard'],'room':'178644'}


def test_public_route_blocks_and_explicit_cash_only_selection():
    o=obs();routes=F.candidate_routes(o);xs=[F.encode(o,r) for r in routes];n=len(F.FEATURES)//2
    assert xs[0]==[0.]*len(F.FEATURES)
    assert xs[1][:n]!=[0.]*n and xs[1][n:]==[0.]*n
    assert xs[-1][:n]==[0.]*n and xs[-1][n:]!=[0.]*n
    model={'feature_schema':F.SCHEMA,'features':list(F.FEATURES),'weights':[0.]*len(F.FEATURES),'minimum_predicted_gain':0.}
    assert F.choose(o,model)==routes[0]
    model['weights'][n]=5
    assert F.choose(o,model)==routes[-1]
    model['minimum_predicted_gain']=6
    assert F.choose(o,model)==routes[0]
    leaked=copy.deepcopy(o);leaked['state']['hands']=[[1,2]]
    with pytest.raises(ValueError):F.encode(leaked,routes[1])

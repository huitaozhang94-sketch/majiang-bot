from training import native_aligned_route as A


def obs(suits=None,melds=None):
    codes=suits or [0,0,1,2,3,4,5,6,7,8,8,8,7,6]
    return {'state':{'my_index':0,'dingque':2,'hand':[{'suit':t//9,'rank':t%9+1} for t in codes],
        'melds':melds or []},'available':['discard'],'room':'178644'}


def test_already_pure_requires_complete_physical_inventory_and_compatible_melds():
    assert A.already_pure(obs(),0)
    assert not A.already_pure(obs([0]*5+[1]*4+[2]*5),0)
    assert not A.already_pure(obs([0]*4+[1]*3+[2]*3+[9]*4),0)
    o=obs();o['state']['dingque']=0;assert not A.already_pure(o,0)
    m=[{'type':'peng','tiles':[{'suit':1,'rank':1}]*3}]
    assert not A.already_pure(obs([0,0,1,2,3,4,5,6,7,8,8],m),0)


def test_only_pure_target_uses_native_value_and_mixed_route_stays_fixed(monkeypatch):
    p=A.NativeAlignedRoutePolicy.__new__(A.NativeAlignedRoutePolicy);p.configure(0,{'mode':'flush','suit':0},'offline:aligned')
    monkeypatch.setattr(A.BASE.RecordedNativePolicy,'__call__',lambda self,o,l:'native-value')
    monkeypatch.setattr(A.NativeRoutePolicy,'__call__',lambda self,o,l:'fixed-target')
    assert p(obs(),[])=='native-value'
    assert p(obs([0,0,1,2,3,4,5,6,7,8,8,8,7,9]),[])=='fixed-target'
    p.configure(1,{'mode':'flush','suit':0},'offline:aligned')
    assert p(obs(),[])=='fixed-target'


def test_table_executor_mro_reaches_aligned_route_after_selecting_once():
    mro=A.OfflineAlignedRouteTablePolicy.mro()
    assert mro.index(A.OfflineNativeRouteTablePolicy)<mro.index(A.NativeAlignedRoutePolicy)<mro.index(A.NativeRoutePolicy)

import copy
from training import native_route_selector as S
from training.native_route_features import FEATURES,SCHEMA


def public_obs(hero=0,dingque=(2,1,1,0)):
    hand=[{'suit':s,'rank':r} for s,rs in [(0,[1,1,2,3,4,5,6]),(1,[1,2,3,4,5,6,7])] for r in rs]
    return {'state':{'my_index':hero,'dingque':2,'dingque_suits':list(dingque),'hand':hand,'melds':[]},'available':['discard'],'room':'178644'}


def policy(monkeypatch):
    p=S.OfflineNativeRoutePolicy.__new__(S.OfflineNativeRoutePolicy)
    p.model={'feature_schema':SCHEMA,'features':list(FEATURES),'weights':[0.]*len(FEATURES),'minimum_predicted_gain':0.}
    p.model['weights'][len(FEATURES)//2]=5.
    monkeypatch.setattr(S.NativeRoutePolicy,'__call__',lambda self,obs,legal:copy.deepcopy(self.route))
    p.begin_episode(0,856000,enabled=True);return p


def test_route_chosen_once_for_hero_after_dingque_and_reset_per_game(monkeypatch):
    p=policy(monkeypatch)
    assert p(public_obs(dingque=(2,None,1,0)),[])['mode']=='auto' and not p.selected
    assert p(public_obs(hero=1),[])['mode']=='auto' and not p.selected
    assert p(public_obs(),[])['mode']=='seven_pairs' and p.selected
    changed=public_obs();changed['state']['hand']=changed['state']['hand'][:3]
    assert p(changed,[])['mode']=='seven_pairs'  # no re-ranking a later public state
    p.begin_episode(0,856001,enabled=False)
    assert p(public_obs(),[])['mode']=='auto' and p.selection is None


def test_first_win_offer_keeps_native_even_when_pair_route_has_high_prediction(monkeypatch):
    p=policy(monkeypatch);o=public_obs();o['available']=['hu','guo']
    assert p(o,[])['mode']=='auto' and p.selected

import io
import json
from training import native_route_policy as P


def observation():
    hand=[{'suit':0,'rank':r} for r in (1,1,2,3,4,5,6)]+[{'suit':1,'rank':r} for r in (1,2,3,4,5,6,7)]
    return {'state':{'my_index':0,'dingque':2,'hand':hand,'melds':[]},'available':['discard'],'room':'178644'}


def test_complete_preoutcome_routes_exclude_lack_and_keep_pairs_only_closed():
    obs=observation();routes=P.candidate_routes(obs)
    assert routes==[{'mode':'auto','suit':None},{'mode':'flush','suit':0},{'mode':'flush','suit':1},{'mode':'seven_pairs','suit':None}]
    obs['state']['hand']=obs['state']['hand'][3:]
    obs['state']['melds']=[{'type':'peng','tiles':[{'suit':0,'rank':1}]*3}]
    assert P.candidate_routes(obs)==[{'mode':'auto','suit':None},{'mode':'flush','suit':0}]


def test_route_control_applies_only_to_the_selected_hero(monkeypatch):
    policy=P.NativeRoutePolicy.__new__(P.NativeRoutePolicy);policy.configure(0,{'mode':'flush','suit':0},'offline:1')
    echo={'status':'active','mode':'flush','suit':0,'generation':1,'scope_id':'offline:1'}
    replies=''.join(json.dumps({'response':{'action_type':'guo','analysis':{'manual_plan':echo}}})+'\n' for _ in range(2))
    policy.p=type('Pipe',(),{'stdin':io.StringIO(),'stdout':io.StringIO(replies)})()
    monkeypatch.setattr(P.N,'_canonical_state',lambda obs:obs['state'])
    monkeypatch.setattr(P.N,'map_live_action',lambda reply,legal:legal[0])
    legal=[{'type':'guo'}]
    policy({'state':{'my_index':0},'available':['guo']},legal)
    policy({'state':{'my_index':1},'available':['guo']},legal)
    a,b=map(json.loads,policy.p.stdin.getvalue().splitlines())
    assert a['manual_plan']=={'mode':'flush','suit':0,'generation':1,'scope_id':'offline:1'}
    assert b['manual_plan']==P.BASE.CONTROLS['manual_plan']
    assert a['big_hand']==b['big_hand']=={'level':1,'step_penalty':.6,'min_draws':6}

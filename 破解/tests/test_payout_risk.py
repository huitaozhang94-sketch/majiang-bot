"""Public payout model validation, severity separation and physical masking."""
import copy
import pytest


def rows():
    result=[]
    for hand in range(12):
        for root in range(4):
            for action in range(3):
                x=[1.]+[0.]*23;x[3]=float(action==2);x[4]=float(root%2)
                loss=(32 if action==2 else 1) if root%2 else 0
                result.append({'hand_id':str(hand),'root_id':f'{hand}-{root}','x':x,
                               'hard_zero':False,'loss':loss})
    return result


def test_two_heads_distinguish_high_payout_from_low_and_preserve_zero_mask():
    from training import payout_risk as P
    data=rows();before=copy.deepcopy(data);model=P.fit(data)
    low,high=copy.deepcopy(data[3]),copy.deepcopy(data[5])
    a,b=P.predict(model,[low,high])
    assert b['expected_loss']>5*a['expected_loss']>0
    high['hard_zero']=True
    assert P.predict(model,[high])[0]['expected_loss']==0
    assert data==before and model['production_enabled'] is False


@pytest.mark.parametrize('field,value',[('loss',-1),('loss',float('inf')),('loss',115),('x',[1.]),('hard_zero','yes')])
def test_invalid_training_rows_are_rejected(field,value):
    from training import payout_risk as P
    data=rows();data[0][field]=value
    with pytest.raises(ValueError):P.fit(data)


def test_positive_loss_cannot_contradict_a_certified_physical_zero():
    from training import payout_risk as P
    data=rows();data[3]['hard_zero']=True
    with pytest.raises(ValueError):P.fit(data)


def test_immediate_multi_ron_transfer_excludes_terminal_refunds_and_keeps_root():
    from training.net_environment import NetBloodBattleEnv
    from training.payout_labels import immediate_loss
    class ResponseFixture(NetBloodBattleEnv):
        def _ron_allowed(self,p,t):return p in (1,2)
        def _value(self,*a,**kw):return 8
        def _draw(self,p):
            self._pay(0,3,40,'dajiao');self.stage='terminal';self.terminal=True
    env=ResponseFixture(2)
    env.stage='discard';env.current_player=0;env.drawn=True
    env.hands[0]=[3];env.dingque[0]=2
    env.last_kong={'player':0,'payments':[{'amount':2}]*3}
    # Controlled legal response fixture isolates accounting from shape scoring.
    before=copy.deepcopy(env.ledger);scores=list(env.scores)
    label=immediate_loss(env,3)
    assert label=={'loss':28,'ron_count':2,'ron_loss':16,'call_transfer_loss':12}
    assert env.ledger==before and env.scores==scores and env.hands[0]==[3]

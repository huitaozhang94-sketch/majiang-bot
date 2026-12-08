from unittest.mock import patch
import pytest
from training import net_terminal as N
from training.environment import BloodBattleEnv

def test_historical_kong_receipts_are_liabilities_not_fresh_income():
    env=BloodBattleEnv(3)
    entries=[{'id':str(p),'payer':p,'receiver':1,'amount':2} for p in (0,2,3)]
    N.restore_kong_liabilities(env,entries,complete=True)
    assert env.scores==[0]*4 and env.ledger==[]
    assert len(env.kong_payments)==3

def test_observed_2111_terminal_residual_can_be_explicitly_reproduced():
    env=BloodBattleEnv(3);env.winners=[3]
    entries=[{'id':'k1-'+str(p),'payer':p,'receiver':1,'amount':2} for p in (0,2,3)]
    entries += [{'id':'k3-'+str(p),'payer':p,'receiver':3,'amount':1} for p in (0,1,2)]
    N.restore_kong_liabilities(env,entries,complete=True)
    with patch.object(env,'_clean',return_value=True),patch.object(env,'_can_hu',side_effect=lambda p,t:p in (0,2)),patch.object(env,'_value',side_effect=lambda p,*args,**kwargs:4 if p==0 else 1):
        env._finish(True)
    assert env.scores==[6,-11,3,2]
    summary=N.terminal_net(env,0)
    assert summary['net_score']==6 and summary['by_reason']=={'dajiao':4,'tuishui':2}

def test_incomplete_historical_liabilities_cannot_be_certified_as_zero():
    with pytest.raises(ValueError):N.restore_kong_liabilities(BloodBattleEnv(3),[],complete=False)

def test_duplicate_or_negative_historical_payment_is_rejected():
    row={'id':'x','payer':0,'receiver':1,'amount':2}
    with pytest.raises(ValueError):N.restore_kong_liabilities(BloodBattleEnv(3),[row,row],complete=True)
    with pytest.raises(ValueError):N.restore_kong_liabilities(BloodBattleEnv(3),[dict(row,amount=-1)],complete=True)

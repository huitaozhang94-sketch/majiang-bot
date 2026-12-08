"""Complete continuation rewards must reconcile future cash, not sunk receipts."""
import copy
import pytest
from collections import Counter
from training.net_environment import NetBloodBattleEnv
from training.net_terminal import restore_kong_liabilities


class PaymentFixture(NetBloodBattleEnv):
    """Physical deck retained; payments and legal choices isolate accounting."""
    def __init__(self):
        super().__init__(2)
        restore_kong_liabilities(self,[],complete=True)
        self._pay(1,0,6,'kong')
        self.stage='hu_response';self.current_player=0;self.phase='root';self.loop=False

    def legal_actions(self):
        if not hasattr(self,'phase'):return super().legal_actions()
        return [] if self.terminal else [{'type':'hu'},{'type':'guo'}] if self.phase=='root' else [{'type':'guo'}]

    def step(self,action):
        assert action in self.legal_actions()
        if self.phase=='root':
            self.accepted=action['type']=='hu'
            if self.accepted:
                self._pay(2,0,4,'hu');self.winners.append(0)
                self.events.append({'type':'hu','winner':0,'from':2,'zimo':False})
            self.phase='future';self.current_player=1
        elif not self.loop:
            if self.accepted:self._pay(3,0,2,'huazhu')
            else:
                self._pay(0,1,6,'tuishui');self._pay(0,2,8,'zimo')
                self.events.append({'type':'hu','winner':2,'from':None,'zimo':True})
            self.terminal=True;self.stage='terminal'
        return self.observe()


def test_full_reward_includes_future_income_losses_and_refunds_not_prior_receipt():
    from training.terminal_targets import terminal_branch
    env=PaymentFixture();before=copy.deepcopy(env.ledger);seen=[]
    def policy(obs,legal):
        assert not {'hands','wall','ledger','hidden_hands','future_draws'} & set(obs['state'])
        seen.append(obs['state']['my_index']);return {'type':'guo'}
    accept=terminal_branch(env,{'type':'hu'},policy)
    decline=terminal_branch(env,{'type':'guo'},policy)
    assert accept['future_net']==6 and accept['terminal_score']==12 and accept['root_score']==6
    assert accept['future_by_reason']=={'hu':4,'huazhu':2}
    assert decline['future_net']==-14 and decline['future_by_reason']=={'tuishui':-6,'zimo':-8}
    assert accept['future_income']==6 and accept['future_payout']==0
    assert decline['future_income']==0 and decline['future_payout']==14
    assert accept['root_world_sha256']==decline['root_world_sha256']
    assert accept['hu_after_root']==1 and decline['hu_after_root']==0
    assert seen==[1,1] and env.ledger==before and env.scores==[6,-6,0,0]


def test_truncated_or_illegal_continuation_is_rejected_not_zero_reward():
    from training.terminal_targets import terminal_branch
    env=PaymentFixture();env.loop=True
    with pytest.raises(ValueError,match='truncated'):
        terminal_branch(env,{'type':'guo'},lambda obs,legal:legal[0],max_steps=2)
    with pytest.raises(ValueError,match='illegal'):
        terminal_branch(env,{'type':'guo'},lambda obs,legal:{'type':'bad'})


def test_missing_historical_coverage_or_broken_root_ledger_is_rejected():
    from training.terminal_targets import terminal_branch
    env=PaymentFixture();env.historical_kong_liabilities_verified=False
    with pytest.raises(ValueError,match='historical'):
        terminal_branch(env,{'type':'hu'},lambda obs,legal:legal[0])
    env.historical_kong_liabilities_verified=True;env.scores[0]+=1
    with pytest.raises((AssertionError,ValueError)):
        terminal_branch(env,{'type':'hu'},lambda obs,legal:legal[0])


def physical_ready_root(dead=False):
    env=NetBloodBattleEnv(0);restore_kong_liabilities(env,[],complete=True)
    env.hands=[ [1,1,2,3,4,6,7,12,13,14,15,16,16,16],[],[],[] ]
    env.melds=[[],[[8]*4],[[5]*4] if dead else [],[]]
    env.meld_kinds=[[],['an'],['an'] if dead else [],[]]
    bag=Counter({t:4 for t in range(27)})
    for h in env.hands:bag.subtract(h)
    for ms in env.melds:
        for m in ms:bag.subtract(m)
    remaining=sorted(bag.elements())
    for p in range(1,4):
        size=13-3*len(env.melds[p]);env.hands[p]=remaining[:size];remaining=remaining[size:]
    env.wall=remaining;env.dingque=[2]*4;env.stage='discard';env.current_player=0;env.drawn=True
    env.assert_invariants();return env


def test_ready_action_pool_counts_public_inventory_and_rejects_dead_waits():
    from training.terminal_targets import action_pool
    assert action_pool(physical_ready_root())==[{'type':'discard','tile':12},{'type':'discard','tile':15}]
    assert action_pool(physical_ready_root(dead=True))==[]

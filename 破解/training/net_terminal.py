"""Exact accounting of a simulated continuation, including past kong exposure."""
from collections import Counter
import copy

def restore_kong_liabilities(env,entries,*,complete):
    if complete is not True:raise ValueError('historical kong liability coverage is incomplete')
    if env.ledger or any(env.scores) or env.kong_payments:raise ValueError('restore requires a fresh zero-continuation root')
    if not isinstance(entries,list):raise ValueError('explicit historical payments required')
    seen=set();payments=[]
    for e in entries:
        if (not isinstance(e,dict) or not isinstance(e.get('id'),str) or not e['id'] or e['id'] in seen
            or type(e.get('payer')) is not int or e['payer'] not in range(4)
            or type(e.get('receiver')) is not int or e['receiver'] not in range(4)
            or e['payer']==e['receiver'] or type(e.get('amount')) is not int or e['amount']<=0):
            raise ValueError('invalid or duplicate historical kong payment')
        seen.add(e['id']);payments.append(dict(copy.deepcopy(e),reason='kong'))
    env.kong_payments=payments
    env.historical_kong_liabilities_verified=True
    # The old receipts are sunk income. Only later refunds/transfers enter the
    # branch's future ledger; replaying the old receipts would double-count it.
    return {'payments':len(payments),'past_income_added_to_future_reward':False}

def terminal_net(env,hero):
    if type(hero) is not int or hero not in range(4) or not env.terminal:raise ValueError('completed hero continuation required')
    sums=[0]*4;categories=Counter()
    for e in env.ledger:
        p,q,a=e['payer'],e['receiver'],e['amount']
        if (type(p) is not int or type(q) is not int or p not in range(4) or q not in range(4)
            or p==q or type(a) is not int or a<0):raise ValueError('invalid terminal payment')
        sums[p]-=a;sums[q]+=a
        if p==hero:categories[e['reason']]-=a
        if q==hero:categories[e['reason']]+=a
    if sum(env.scores)!=0 or sums!=env.scores:raise ValueError('terminal ledger does not reconcile')
    return {'net_score':env.scores[hero],'by_reason':dict(categories),
            'all_seat_scores':list(env.scores),'ledger_conserved':True,
            'historical_kong_liabilities_verified':getattr(env,'historical_kong_liabilities_verified',False),
            'winner_count':len(env.winners),'rule_fingerprint':env.rules_fingerprint,
            'scope':'simulated terminal net after root; not observed real counterfactual income'}

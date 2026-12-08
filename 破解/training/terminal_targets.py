"""Complete simulated continuation labels, isolated from live model inputs.

The supplied continuation policy receives its current actor's public observation
and legal menu only. Collection provenance must identify that policy separately.
"""
from collections import Counter
import copy
import hashlib
import json
from engine import mj_engine as M
from .net_environment import NetBloodBattleEnv
from .net_terminal import terminal_net
from .payout_labels import public_observation
from .public_win_search import _canonical_state

LABEL='complete_native_continuation_future_cash_v1'


def root_digest(env):
    fields=('hands','wall','melds','meld_kinds','discards','discard_history','dingque',
        'scores','winners','ledger','kong_payments','last_kong','current_player','stage',
        'pending','responses','ron_winners','drawn','passed_win_values','dealer_index',
        'last_draw_tile','last_draw_player','opening_dealer_turn','exchange_choices','exchange_direction')
    record={k:getattr(env,k,None) for k in fields}
    record.update(rules=env.rules.to_dict(),rng=env.rng.getstate())
    return hashlib.sha256(json.dumps(record,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def action_pool(env):
    """Ready-discard alternatives or legal ron accept/pass; never decline zimo."""
    if env.terminal:return []
    legal=env.legal_actions()
    if env.stage=='hu_response':
        return [a for a in legal if a['type'] in ('hu','guo')] if {'hu','guo'}<={a['type'] for a in legal} else []
    if (env.stage!='discard' or not env._clean(env.current_player)
            or any(a['type']=='zimo' for a in legal)):
        return []
    from srv.tile_state import visible_counts
    state=_canonical_state(public_observation(env))
    visible=visible_counts(state);p=env.current_player;mk=len(env.melds[p]);choices=[]
    for a in legal:
        if a['type']!='discard':continue
        hand=list(env.hands[p]);hand.remove(a['tile'])
        if any(t//9!=env.dingque[p] and visible.get(t,0)<4 and M.is_hu(hand+[t],mk) for t in range(27)):
            choices.append(copy.deepcopy(a))
    return choices if len(choices)>=2 else []


def terminal_branch(env, action, policy, *, max_steps=2000):
    """Force one legal action, then run the supplied full policy to terminal.

    Future score excludes sunk receipts but includes refunds of those receipts.
    No incomplete branch is permitted to masquerade as a zero-return label.
    """
    if not isinstance(env,NetBloodBattleEnv) or env.terminal:
        raise ValueError('nonterminal net-environment root required')
    if getattr(env,'historical_kong_liabilities_verified',False) is not True:
        raise ValueError('complete historical kong coverage required')
    if type(max_steps) is not int or max_steps<1 or max_steps>2000:
        raise ValueError('bounded complete continuation required')
    if action not in env.legal_actions():raise ValueError('illegal proposed root action')
    env.assert_invariants()
    identity=root_digest(env);branch=copy.deepcopy(env);hero=env.current_player
    root_score=env.scores[hero];begin=len(env.ledger);event_begin=len(env.events)
    trace=[{'p':hero,'a':copy.deepcopy(action)}]
    branch.step(copy.deepcopy(action));branch.assert_invariants()
    while not branch.terminal:
        if len(trace)>=max_steps:raise ValueError('truncated complete continuation')
        legal=branch.legal_actions()
        action=policy(public_observation(branch),copy.deepcopy(legal))
        if action not in legal:raise ValueError('illegal continuation policy action')
        trace.append({'p':branch.current_player,'a':copy.deepcopy(action)})
        branch.step(action);branch.assert_invariants()
    terminal=terminal_net(branch,hero)
    future=Counter();income=Counter();payout=Counter()
    for e in branch.ledger[begin:]:
        if e['receiver']==hero:future[e['reason']]+=e['amount'];income[e['reason']]+=e['amount']
        if e['payer']==hero:future[e['reason']]-=e['amount'];payout[e['reason']]+=e['amount']
    reward=terminal['net_score']-root_score
    if reward!=sum(future.values()) or reward!=sum(income.values())-sum(payout.values()):
        raise ValueError('future reward does not reconcile with incremental ledger')
    if root_digest(env)!=identity:raise ValueError('source root mutated during continuation')
    wins=[e for e in branch.events[event_begin:] if e.get('type')=='hu']
    return {'label_semantics':LABEL,'future_net':reward,'root_score':root_score,
        'terminal_score':terminal['net_score'],'future_by_reason':dict(future),
        'future_income_by_reason':dict(income),'future_payout_by_reason':dict(payout),
        'future_income':sum(income.values()),'future_payout':sum(payout.values()),
        'hu_after_root':int(any(e['winner']==hero for e in wins)),
        'dealin_after_root':int(any(e.get('from')==hero and not e.get('zimo') for e in wins)),
        'steps':len(trace),'action_sha256':hashlib.sha256(json.dumps(trace,sort_keys=True).encode()).hexdigest(),
        'root_world_sha256':identity,'ledger_conserved':terminal['ledger_conserved'],
        'historical_kong_liabilities_verified':True,'prior_receipts_counted_as_future_income':False,
        'scope':'complete simulated future return under supplied frozen continuation; not actual hidden game data'}

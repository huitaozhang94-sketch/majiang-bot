"""Public-root full-terminal action comparisons, offline and experimental.

Unknown tiles are sampled, never reconstructed from later actual outcomes.
No result here is an authenticated real counterfactual or live win probability.
"""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import statistics
from . import real_case_curriculum as C
from .net_environment import NetBloodBattleEnv,NetRulesConfig
from .net_terminal import restore_kong_liabilities,terminal_net
from .public_win_search import public_case,_canonical_state
from .runner import live_baseline_action
from .fast_shanten import offline_acceleration

VERSION='public-terminal-all-actions-historical-kong-v1'


def source_fingerprint():
    root=Path(__file__).resolve().parents[1];h=hashlib.sha256()
    for directory in ('engine','srv','training'):
        for p in sorted((root/directory).glob('*.py')):
            h.update(p.relative_to(root).as_posix().encode());h.update(p.read_bytes())
    return h.hexdigest()


def sample_net_root(value,seed,rules=None,*,kong_history=None,winner_inventory=None):
    rules=rules or NetRulesConfig()
    # public_case refuses unsupported prior kong context instead of assuming
    # that every root is an ordinary draw/discard with no replacement bonus.
    case=public_case(value)
    state=case['observation']
    winners=state.get('won_players') or [];kinds={}
    if winners:
        if (not isinstance(winner_inventory,dict) or winner_inventory.get('public_sha256')!=C.public_input_sha(case,include_verification=True)
                or not isinstance(winner_inventory.get('kinds'),dict)):
            raise C.RootRejected('missing_or_unbound_winner_inventory')
        kinds={p:winner_inventory['kinds'].get(str(p)) for p in winners}
        if set(winner_inventory['kinds'])!={str(p) for p in winners} or any(k not in ('hu','zimo') for k in kinds.values()):
            raise C.RootRejected('invalid_winner_inventory')
    env,hero,meta=C.sample_root(case,seed,rules,env_class=NetBloodBattleEnv,allow_meld_response=True,winner_kinds=kinds)
    env.last_draw_tile=C._tile(state['drawn_tile']) if state.get('drawn_tile') is not None else None
    env.last_draw_player=hero if env.last_draw_tile is not None else None
    env.opening_dealer_turn=False
    kongs={(p,m[0],k) for p in range(4) for m,k in zip(env.melds[p],env.meld_kinds[p]) if k!='peng'}
    entries=[]
    if kongs:
        if (not isinstance(kong_history,dict) or kong_history.get('complete') is not True
                or kong_history.get('public_sha256')!=C.public_input_sha(case,include_verification=True)):
            raise C.RootRejected('missing_or_unbound_historical_kong_ledger')
        events=kong_history.get('events')
        if not isinstance(events,list):raise C.RootRejected('missing_historical_kong_events')
        covered=[]
        for e in events:
            if not isinstance(e,dict):raise C.RootRejected('invalid_historical_kong_event')
            identity=(e.get('player'),e.get('tile'),e.get('kind'));covered.append(identity)
            if identity not in kongs:raise C.RootRejected('historical_kong_not_in_public_melds')
            if not isinstance(e.get('payments'),list) or not e['payments']:raise C.RootRejected('missing_historical_kong_payments')
            for payment in e['payments']:
                if payment.get('receiver')!=e['player']:raise C.RootRejected('historical_kong_recipient_mismatch')
                entries.append(copy.deepcopy(payment))
        if len(covered)!=len(set(covered)) or set(covered)!=kongs:raise C.RootRejected('historical_kong_coverage_mismatch')
    elif kong_history and kong_history.get('events'):raise C.RootRejected('unexpected_historical_kong_ledger')
    try:restore_kong_liabilities(env,entries,complete=True)
    except ValueError as exc:raise C.RootRejected('invalid_historical_kong_ledger',str(exc))
    meta.update(schema=VERSION,historical_kong_liabilities_verified=True,
                historical_kong_refunds_reconstructed=True,root_type=env.stage,
                sampler_caveats=[c for c in meta['sampler_caveats'] if 'past score transfers' not in c])
    meta['sampler_caveats'].extend(['hidden allocation is a physical prior, not a calibrated opponent posterior',
        'multi-ron call-transfer allocation and pass restrictions require sensitivity scenarios'])
    env.assert_invariants()
    return env,hero,meta


def _branch(initial,hero,action,policy,max_steps):
    env=copy.deepcopy(initial);trace=[];step=0;cancelled=False
    if env.stage=='hu_response':
        source=env.pending['source'];incoming=env.pending['tile']
        order=[(source+i)%4 for i in range(1,4)]
        for p in order[:order.index(hero)]:
            if p in env.winners or not env._ron_allowed(p,incoming):continue
            env.current_player=p
            a=policy(env.observe(),env.legal_actions());trace.append({'player':p,'action':a})
            if a=={'type':'hu'}:env._win(p,source);env.ron_winners.append(p)
            elif a=={'type':'guo'}:env._record_passed_win(p)
            else:raise C.RootRejected('invalid_prior_ron_policy')
        env.current_player=hero
    # Pung/kong cannot preempt another actor's ron. All candidate actions use
    # this identical prelude; each opponent receives only its own public view.
    if env.stage=='meld_response':
        source=env.pending['source'];t=env.pending['tile'];claimants=[]
        for i in range(1,4):
            p=(source+i)%4
            if p==hero or p in env.winners or not env._ron_allowed(p,t):continue
            env.current_player=p;env.stage='hu_response'
            a=policy(env.observe(),env.legal_actions());trace.append({'player':p,'action':a})
            if a=={'type':'hu'}:claimants.append(p)
            elif a=={'type':'guo'}:env._record_passed_win(p)
            else:raise C.RootRejected('invalid_ron_prelude_policy')
        if claimants:
            env.ron_winners=[]
            for p in claimants:
                env.current_player=p;env._win(p,source);env.ron_winners.append(p)
            env._after_hu();cancelled=True
        else:env.current_player=hero;env.stage='meld_response'
    if not cancelled:
        if action not in env.legal_actions():raise C.RootRejected('candidate_not_legal_in_world')
        trace.append({'player':hero,'action':action});env.step(action);step+=1;env.assert_invariants()
    while not env.terminal:
        if step>=max_steps:raise C.RootRejected('truncated_continuation')
        obs=env.observe();legal=env.legal_actions();a=policy(obs,copy.deepcopy(legal))
        if a not in legal:raise C.RootRejected('illegal_rollout_action')
        trace.append({'player':env.current_player,'action':a});env.step(a);env.assert_invariants();step+=1
    result=terminal_net(env,hero)
    hu=[e for e in env.events if e.get('type')=='hu']
    return dict(result,steps=step,first_action=action,call_cancelled_by_ron=cancelled,
        hu_after_root=int(any(e['winner']==hero for e in hu)),
        dealin_after_root=int(any(e.get('from')==hero and not e.get('zimo') for e in hu)),
        trajectory_sha256=C._digest(trace))


def compare_actions(value,*,world_seeds,rules=None,kong_history=None,winner_inventory=None,policy=None,max_steps=2000,repeat_order=True):
    if (not isinstance(world_seeds,list) or not world_seeds or any(type(s) is not int for s in world_seeds)
            or len(set(world_seeds))!=len(world_seeds) or type(max_steps) is not int or max_steps<1):raise ValueError('unique integer seeds and positive step limit required')
    rules=rules or NetRulesConfig();policy=policy or live_baseline_action
    before=source_fingerprint();rows=[];errors=[];actions=None;meta=None
    with offline_acceleration():
        for seed in world_seeds:
            try:
                env,hero,meta=sample_net_root(value,seed,rules,kong_history=kong_history,winner_inventory=winner_inventory)
                legal=env.legal_actions()
                if actions is None:actions=copy.deepcopy(legal)
                if legal!=actions:raise C.RootRejected('root_menu_changed_across_worlds')
                world=C._digest({'hands':env.hands,'wall':env.wall})
                results=[_branch(env,hero,a,policy,max_steps) for a in actions]
                if repeat_order and seed==world_seeds[0]:
                    reverse=[_branch(env,hero,a,policy,max_steps) for a in reversed(actions)]
                    if results!=list(reversed(reverse)):raise C.RootRejected('rollout_order_or_deadline_sensitive')
                rows.append({'seed':seed,'world_sha256':world,'results':results})
            except (C.RootRejected,ValueError,AssertionError) as exc:
                errors.append({'seed':seed,'reason':getattr(exc,'reason',type(exc).__name__),'detail':str(exc)})
    if source_fingerprint()!=before:errors.append({'reason':'source_changed_during_evaluation'})
    valid=len(rows)==len(world_seeds) and not errors
    estimates=[]
    if rows:
        for i,a in enumerate(actions):
            group=[r['results'][i] for r in rows]
            estimates.append({'action':a,'mean_net_score':statistics.mean(g['net_score'] for g in group),
                'hu_rate':statistics.mean(g['hu_after_root'] for g in group),
                'dealin_rate':statistics.mean(g['dealin_after_root'] for g in group)})
    return {'schema':VERSION,'valid':valid,'samples':rows,'rejections':errors,'estimates':estimates,
            'source_sha256':before,'rules':rules.to_dict(),'rules_fingerprint':rules.fingerprint(),
            'metadata':meta,'worlds_requested':len(world_seeds),'complete_worlds':len(rows),
            'all_root_actions_compared':actions,'production_recommendation':None,
            'real_game_calibrated':False,'historical_counterfactual_verified':False,
            'scope':'paired complete conditional-model terminal net; not proof of live improvement'}

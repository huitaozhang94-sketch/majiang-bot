"""Experimental public-conditioned accept/continue comparison data, offline.

World allocation and subsequent wall ordering use disjoint random seeds. This
finite physical prior is not a calibrated posterior or a live-room probability.
No actual environment or actual concealed tiles are accepted by this API.
"""
import argparse
from collections import Counter
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time
from . import real_case_curriculum as C,profit_runner as R
from .public_provenance import apply_verified_clearance
from .fast_shanten import offline_acceleration
from .rules import ProfitRulesConfig
from .runner import live_baseline_action,map_live_action,_write_json

VERSION='public-physical-win-comparison-clearance-v2'
POLICY='frozen_live_rules_public_observation_only'


def source_fingerprint():
    h=hashlib.sha256(R.source_fingerprint().encode())
    for name in ('real_case_curriculum.py','public_provenance.py','public_win_search.py'):
        h.update(name.encode());h.update(Path(__file__).with_name(name).read_bytes())
    return h.hexdigest()


def public_case(value):
    """Native public observation or white-listed historical case -> case."""
    if not isinstance(value,dict):raise C.RootRejected('public_observation_required')
    if 'observation' in value:
        state=value['observation'];available=value.get('available',[])
    else:
        state=value.get('state',value);available=value.get('available',[])
    if not isinstance(state,dict) or not isinstance(available,list):raise C.RootRejected('invalid_public_observation')
    context=state.get('root_context')
    if context is not None and not isinstance(context,dict):raise C.RootRejected('unsupported_root_win_context')
    if ((context and any(context.values())) or any(state.get(k) for k in
            ('last_kong','replacement_draw','gang_shang','qiang_gang','haidi'))):
        raise C.RootRejected('unsupported_root_win_context')
    s={k:copy.deepcopy(state[k]) for k in C.PUBLIC_FIELDS if k in state}
    if 'dingque_suit' not in s and 'dingque' in state:s['dingque_suit']=copy.deepcopy(state['dingque'])
    if 'pending_tile' not in s and state.get('current_tile') is not None:s['pending_tile']=copy.deepcopy(state['current_tile'])
    # Do not invent drawn-tile identity, meld provenance or ron response order.
    return {**{k:copy.deepcopy(value.get(k)) for k in ('case_id','hand_id','group_id','split','source','time')},
            'available':list(available),'observation':s}


def _canonical_state(obs):
    s=copy.deepcopy(obs['state']);own=s['my_index']
    def seat_map(v):return {str(i):x for i,x in enumerate(v)} if isinstance(v,list) else v
    def melds(values,kinds,seat):
        return [m if isinstance(m,dict) else {'type':'peng' if kinds[i]=='peng' else 'gang',
                'tiles':m,'kind':kinds[i],'gang_kind':kinds[i],'concealed':kinds[i]=='an',
                'from_who':seat if kinds[i]=='an' else None} for i,m in enumerate(values)]
    s['dingque_suit']=s.get('dingque_suit',s.get('dingque'));s['pending_tile']=s.get('current_tile')
    s['last_discard_player']=s.get('pending_source')
    s['melds']=melds(s.get('melds',[]),s.get('meld_kinds',[]),own)
    om=s.get('opponent_melds',[]);ok=s.get('opponent_meld_kinds',[])
    s['opponent_melds']={str(p):melds(C._seat(om,p,[]),C._seat(ok,p,[]),p) for p in range(4) if p!=own}
    s['discards']=seat_map(s.get('discards',[]));s['dingque_suits']=seat_map(s.get('dingque_suits',[]))
    return s


def public_discard(obs,legal):
    """Use fixed discard evaluation, bypassing only the automatic hu entry."""
    from srv import decider as D
    state=_canonical_state(obs);choices=[a for a in legal if a['type']=='discard']
    if not choices:raise C.RootRejected('no_legal_discard_continuation')
    # No gang menu: omitted kong actions are reported, never called optimal.
    response=D.decide_discard(D.hand_from_state(state),D.meld_k_from_state(state),state,['discard'],
                              request={'state':state,'available':['discard']})
    return map_live_action(response,choices)


def _branch(initial,hero,first,rollout_seed,max_steps):
    env=copy.deepcopy(initial);start=env.scores[hero];steps=0;next_offer=None;offer_count=0
    world_hash=C._digest({'hands':env.hands,'wall':env.wall})
    trace=[{'player':hero,'action':first}]
    env.step(first);env.assert_invariants();steps+=1
    while not env.terminal:
        if steps>=max_steps:raise C.RootRejected('truncated_continuation')
        obs=env.observe();legal=env.legal_actions()
        if env.current_player==hero and obs['state'].get('win_offer'):
            offer_count+=1
            if next_offer is None:next_offer={'step':steps,**copy.deepcopy(obs['state']['win_offer'])}
        # Each actor sees their own legitimate hand via observe(), never the
        # entire world's concealed state or future wall.
        action=live_baseline_action(obs,legal)
        trace.append({'player':env.current_player,'action':action})
        env.step(action);env.assert_invariants();steps+=1
    hu=dealin=0
    for e in env.events:
        if e.get('type')=='hu':
            hu+=int(e['winner']==hero)
            dealin+=int(e.get('from')==hero and not e.get('zimo'))
    return {'terminal':True,'steps':steps,'net_score':env.scores[hero]-start,
            'hu_after_root':int(hu>0),'dealin_after_root':int(dealin>0),
            'next_win_available':int(next_offer is not None),'next_win_offer':next_offer,'next_win_offer_count':offer_count,
            'first_action':first,'initial_world_fingerprint':world_hash,'rollout_seed':rollout_seed,
            'public_action_trajectory_sha256':C._digest(trace)}


def _estimate(values,seed,kind='net'):
    mean=statistics.mean(values);n=len(values)
    if kind=='event':
        z=1.96;den=1+z*z/n;center=(mean+z*z/(2*n))/den
        radius=z*math.sqrt(mean*(1-mean)/n+z*z/(4*n*n))/den
        return {'mean':mean,'ci95':[max(0.,center-radius),min(1.,center+radius)],'samples':n,
                'method':'marginal95% Wilson interval over sampled model worlds, not real-game calibration'}
    if kind=='paired_event':
        radius=math.sqrt(2*math.log(40)/n)
        return {'mean':mean,'ci95':[max(-1.,mean-radius),min(1.,mean+radius)],'samples':n,
                'method':'marginal95% Hoeffding interval for bounded paired-world contrasts'}
    if n<2:return {'mean':mean,'ci95':None,'samples':n,'small_sample':True}
    rng=random.Random(seed)
    means=sorted(statistics.mean(rng.choices(values,k=n)) for _ in range(2000))
    exploratory=[means[49],means[1949]]
    return {'mean':mean,'ci95':(exploratory if n>=30 and len(set(values))>1 else None),
            'exploratory_bootstrap_ci95':exploratory,'samples':n,'small_sample':n<30,'zero_sample_variance':len(set(values))==1,
            'method':'exploratory paired hidden-world percentile bootstrap; model uncertainty, not historical game confidence'}


def search(observation,worlds=16,world_seed_start=81200,rollout_seed_start=91200,rules=None,max_steps=2000,diagnostic_worlds=1,clearance_catalog=None):
    if type(worlds) is not int or not 1<=worlds<=4096 or type(max_steps) is not int or max_steps<1:raise ValueError('invalid search size')
    if type(world_seed_start) is not int or type(rollout_seed_start) is not int:raise ValueError('integer seeds required')
    if type(diagnostic_worlds) is not int or not 0<=diagnostic_worlds<=worlds:raise ValueError('invalid diagnostic world count')
    ws=list(range(world_seed_start,world_seed_start+worlds));rs=list(range(rollout_seed_start,rollout_seed_start+worlds))
    if set(ws)&set(rs):raise ValueError('world and rollout seeds must be disjoint')
    rules=ProfitRulesConfig(**rules) if isinstance(rules,dict) else rules or ProfitRulesConfig()
    if not isinstance(rules,ProfitRulesConfig):raise ValueError('explicit profit experimental rules required')
    started=time.perf_counter();source=source_fingerprint();rows=[];rejected=[];case=None;fixed_decline=None;diagnostics=[];sampler_meta=None;binding=None
    try:
        case=public_case(observation)
        if clearance_catalog is not None:
            try:case,binding=apply_verified_clearance(case,clearance_catalog)
            except (ValueError,OSError,KeyError) as exc:raise C.RootRejected('provenance_binding_rejected',str(exc))
        s=case['observation']
        if s.get('is_my_turn') is not True:
            source_seat=s.get('pending_source',s.get('last_discard_player'));hero=s.get('my_index')
            if s.get('pending_tile') is None:raise C.RootRejected('missing_pending_tile')
            if type(source_seat) is not int:raise C.RootRejected('missing_pending_source')
            if hero!=(source_seat+1)%4:raise C.RootRejected('unknown_prior_ron_responses')
        with offline_acceleration():
            for world_seed,rollout_seed in zip(ws,rs):
                try:
                    env,hero,meta=C.sample_root(case,world_seed,rules)
                    sampler_meta=meta
                    quoted=case['observation'].get('win_offer')
                    if quoted is not None:
                        rebuilt=env.observe()['state'].get('win_offer')
                        fields=('kind','payment_per_payer','payers','total_income')
                        if (not isinstance(quoted,dict) or not rebuilt
                                or any(quoted.get(k)!=rebuilt.get(k) for k in fields)):
                            raise C.RootRejected('public_win_offer_context_mismatch')
                    # World seed allocates hands/wall multiset; rollout seed
                    # orders that wall. Both interventions share the result.
                    random.Random(rollout_seed).shuffle(env.wall)
                    legal=env.legal_actions();accept=next((a for a in legal if a['type'] in ('hu','zimo')),None)
                    if accept is None:raise C.RootRejected('root_has_no_legal_win')
                    if fixed_decline is None:
                        fixed_decline=({'type':'guo'} if env.stage=='hu_response' else public_discard(env.observe(),legal))
                    if fixed_decline not in legal:raise C.RootRejected('public_continuation_not_legal_in_sample')
                    a=_branch(env,hero,accept,rollout_seed,max_steps);b=_branch(env,hero,fixed_decline,rollout_seed,max_steps)
                    keys=('net_score','hu_after_root','dealin_after_root','next_win_available')
                    rows.append({'world_seed':world_seed,'rollout_seed':rollout_seed,'accept':a,'decline':b,
                                 'accept_minus_decline':{k:a[k]-b[k] for k in keys}})
                    if len(diagnostics)<diagnostic_worlds:
                        # Same physical world and actions, reversed execution
                        # order. Detect cache/deadline sensitivity explicitly.
                        rb=_branch(env,hero,fixed_decline,rollout_seed,max_steps)
                        ra=_branch(env,hero,accept,rollout_seed,max_steps)
                        diagnostics.append({'world_seed':world_seed,'rollout_seed':rollout_seed,
                            'primary_order':['accept','decline'],'repeat_order':['decline','accept'],
                            'accept_repeat':ra,'decline_repeat':rb,
                            'accept_sequence_changed':a['public_action_trajectory_sha256']!=ra['public_action_trajectory_sha256'],
                            'decline_sequence_changed':b['public_action_trajectory_sha256']!=rb['public_action_trajectory_sha256'],
                            'accept_net_delta':ra['net_score']-a['net_score'],'decline_net_delta':rb['net_score']-b['net_score']})
                except (C.RootRejected,ValueError,AssertionError) as exc:
                    rejected.append({'world_seed':world_seed,'rollout_seed':rollout_seed,
                                     'reason':getattr(exc,'reason',type(exc).__name__),'detail':str(exc)})
    except C.RootRejected as exc:rejected.append({'reason':exc.reason,'detail':str(exc)})
    if source_fingerprint()!=source:rejected.append({'reason':'source_changed_during_search'})
    keys=('net_score','hu_after_root','dealin_after_root','next_win_available')
    estimates={branch:{k:_estimate([row[branch][k] for row in rows],4441+i,
                        kind=('net' if k=='net_score' else 'paired_event' if branch=='accept_minus_decline' else 'event'))
                        for i,k in enumerate(keys)}
               for branch in ('accept','decline','accept_minus_decline')} if rows else {}
    return {'schema':VERSION,'valid':len(rows)==worlds and not rejected,'counts':{
                'public_roots':1,'historical_hands':int(bool(case and case.get('hand_id'))),
                'hidden_worlds_requested':worlds,'hidden_worlds':len(rows),
                'primary_terminal_branches':2*len(rows),'diagnostic_terminal_branches':2*len(diagnostics),
                'terminal_branches':2*len(rows)+2*len(diagnostics)},
            'samples':rows,'rejections':rejected,'estimates':estimates,
            'public_sha256':C.public_input_sha(case,include_verification=True) if case else None,
            'source_public_sha256':C.public_input_sha(case) if case else None,
            'conditioned_public_sha256':C.public_input_sha(case,include_verification=True) if case else None,
            'case_metadata':{k:case.get(k) for k in ('case_id','hand_id','group_id','split')} if case else {},
            'rules':rules.to_dict(),'rules_fingerprint':rules.fingerprint(),'source_sha256':source,
            'adapter_sha256':hashlib.sha256(Path(C.__file__).read_bytes()).hexdigest(),
            'executor_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'world_seeds':ws,'rollout_seeds':rs,'continuation_policy':POLICY,
            'baseline_time_budgeted':True,'execution_sensitivity':{
                'paired_worlds_repeated_in_reverse_order':len(diagnostics),'comparisons':diagnostics,
                'sequence_sensitive_worlds':sum(d['accept_sequence_changed'] or d['decline_sequence_changed'] for d in diagnostics),
                'strict_reproducibility_established':False,
                'caveat':'frozen source still uses wall-clock deadlines; cache and system load may change choices'},
            'sampler_metadata':sampler_meta,
            'provenance_binding':binding,
            'public_root':case,
            'decline_executor':{'root_rule':'fixed_public_discard_only','action':fixed_decline,
                'omitted_root_actions':['kong','alternative_discards'],'optimality_claim':False},
            'label_scope':'net ledger increment and hu/dealin events after this root only; prior events excluded',
            'root_context_reconstructed':False,
            'root_scoring_context':'plain-win context assumption; prior kong/haidi/rob context and ledger not reconstructed; not exact immediate live income',
            'assumptions':['uniform physical unknown allocation; past opponent tactics and winner shapes not conditioned',
                ('verified public clearance constraints applied by exact completion-count DP' if sampler_meta and sampler_meta['hidden_lack_suit_history_conditioned'] else
                 'no verified clearance evidence supplied; unknown hands remain an unconditioned physical prior and may contradict actual past clearing'),
                'zero prior ledger and unavailable historical kong refunds',
                'only immediate-next-seat ron roots; no unknown earlier ron response reconstruction',
                'fixed frozen-rule continuation policy; cannot evaluate a newly deployed Q-driven policy'],
            'recommendation':None,'real_game_calibrated':False,'historical_counterfactual_verified':False,
            'next_step':'comparison_data_only_no_production_integration','seconds':time.perf_counter()-started}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',required=True,help='one public case/observation JSON')
    p.add_argument('--output',required=True);p.add_argument('--worlds',type=int,default=16)
    p.add_argument('--world-seed-start',type=int,default=81200);p.add_argument('--rollout-seed-start',type=int,default=91200)
    p.add_argument('--diagnostic-worlds',type=int,default=1)
    p.add_argument('--clearance-catalog',help='bind exact frozen public input to audited per-seat clearance evidence')
    p.add_argument('--rules');a=vars(p.parse_args());path=a.pop('input');output=a.pop('output')
    if a.get('rules'):a['rules']=json.loads(Path(a['rules']).read_text(encoding='utf8'))
    result=search(json.loads(Path(path).read_text(encoding='utf8')),**a);_write_json(output,result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('samples',)},ensure_ascii=False,indent=2))
    if not result['valid']:raise SystemExit(1)


if __name__=='__main__':main()

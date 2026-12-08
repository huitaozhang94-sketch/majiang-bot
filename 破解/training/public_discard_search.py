"""Offline public-world comparisons before a win; no live recommendations."""
import hashlib
from pathlib import Path
import random
import time
from . import public_win_search as S, real_case_curriculum as C
from . import public_provenance as V
from .rules import ProfitRulesConfig
from .fast_shanten import offline_acceleration


def source_fingerprint():
    h=hashlib.sha256(S.source_fingerprint().encode())
    for path in (Path(__file__),Path(V.__file__)):
        h.update(path.name.encode());h.update(path.read_bytes())
    return h.hexdigest()


def search(observation, candidates, worlds=16, world_seed_start=86000,
           rollout_seed_start=96000, rules=None, max_steps=2000, catalog=None):
    if (not isinstance(candidates,list) or not candidates or len(candidates)>4
            or any(type(c) is not int or not 0<=c<27 for c in candidates)
            or len(set(candidates))!=len(candidates)):
        raise ValueError('provide one to four unique public tile codes')
    if type(worlds) is not int or not 1<=worlds<=4096 or type(max_steps) is not int or max_steps<1:
        raise ValueError('invalid comparison size')
    if type(world_seed_start) is not int or type(rollout_seed_start) is not int:
        raise ValueError('integer seeds required')
    ws=list(range(world_seed_start,world_seed_start+worlds))
    rs=list(range(rollout_seed_start,rollout_seed_start+worlds))
    if set(ws)&set(rs):raise ValueError('world and rollout seeds must be disjoint')
    config=ProfitRulesConfig(**rules) if isinstance(rules,dict) else rules or ProfitRulesConfig()
    if not isinstance(config,ProfitRulesConfig):raise ValueError('explicit experimental rules required')
    started=time.perf_counter();source=source_fingerprint();rows=[];errors=[]
    case=None;baseline=None;metadata=None;gate=None
    try:
        case=S.public_case(observation)
        if catalog is not None:
            case,gate=V.apply_verified_clearance(case,catalog)
        if case['observation'].get('is_my_turn') is not True:
            raise C.RootRejected('discard_requires_confirmed_own_turn')
        with offline_acceleration():
            for wseed,rseed in zip(ws,rs):
                try:
                    env,hero,metadata=C.sample_root(case,wseed,config)
                    legal=env.legal_actions()
                    state=case['observation']
                    if (state.get('has_drawn') is None and state.get('drawn_tile') is None
                            and env._can_hu(hero)):
                        raise C.RootRejected('unknown_draw_phase_for_complete_hand')
                    if any(a['type'] in ('hu','zimo') for a in legal):
                        raise C.RootRejected('use_win_search_for_legal_win')
                    actions=[{'type':'discard','tile':code} for code in candidates]
                    if any(a not in legal for a in actions):
                        raise C.RootRejected('illegal_public_candidate')
                    if baseline is None:baseline=S.public_discard(env.observe(),legal)
                    # This is one fixed public action set, never each world's
                    # hidden best action. All actions share the same wall order.
                    random.Random(rseed).shuffle(env.wall)
                    choices={a['tile']:a for a in [baseline]+actions}
                    outcomes={str(code):S._branch(env,hero,a,rseed,max_steps)
                              for code,a in choices.items()}
                    reference=outcomes[str(baseline['tile'])]
                    differences={code:{key:value[key]-reference[key]
                                 for key in ('net_score','hu_after_root','dealin_after_root')}
                                 for code,value in outcomes.items()}
                    rows.append({'world_seed':wseed,'rollout_seed':rseed,
                                 'actions':outcomes,'minus_baseline':differences})
                except (C.RootRejected,ValueError,AssertionError) as exc:
                    errors.append({'world_seed':wseed,'reason':getattr(exc,'reason',type(exc).__name__),
                                   'detail':str(exc)})
    except (C.RootRejected,ValueError) as exc:
        errors.append({'reason':getattr(exc,'reason',type(exc).__name__),'detail':str(exc)})
    if source_fingerprint()!=source:errors.append({'reason':'source_changed_during_comparison'})
    estimates={}
    if rows:
        for code in rows[0]['actions']:
            estimates[code]={key:S._estimate([r['minus_baseline'][code][key] for r in rows],6401+i,
                                             kind='net' if key=='net_score' else 'paired_event')
                             for i,key in enumerate(('net_score','hu_after_root','dealin_after_root'))}
    return {'schema':'experimental-public-discard-comparison-v1','valid':len(rows)==worlds and not errors,
            'public_sha256':C.public_input_sha(case) if case else None,
            'conditioned_public_sha256':C.public_input_sha(case,include_verification=True) if case else None,
            'case_metadata':{k:case.get(k) for k in ('case_id','hand_id','group_id','split')} if case else {},
            'counts':{'public_roots':1,'hidden_worlds':len(rows),
                      'terminal_branches':sum(len(r['actions']) for r in rows)},
            'candidate_tiles':candidates,'baseline_action':baseline,'samples':rows,
            'paired_estimates':estimates,'rejections':errors,'sampler_metadata':metadata,
            'provenance_gate':gate,'source_sha256':source,'rules':config.to_dict(),
            'label_scope':'events and net score after root; previous score/events are excluded',
            'continuation_policy':S.POLICY,'baseline_time_budgeted':True,
            'assumptions':['fixed rule policy after the selected root action',
                           'finite conditional physical prior, not calibrated opponent tactics',
                           'historical kong refunds and complete inactive winning shapes unavailable'],
            'omitted_actions':['kong','discards outside the declared candidate set'],
            'optimality_claim':False,'recommendation':None,'real_game_calibrated':False,
            'seconds':time.perf_counter()-started}

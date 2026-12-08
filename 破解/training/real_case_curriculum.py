"""Public historical roots with explicitly sampled unknown tiles, offline only.

This is an experimental continuation curriculum, not a reconstruction of the
historical hidden hands, wall, actions, income, or a certified room simulator.
Only the three named public input files are opened. Historical outcomes and
responses are never an input. Missing ron tiles/sources are not inferred from
the river tail. Scores/ledger start at zero: rewards are continuation net income.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import copy
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
import random

from .environment import BloodBattleEnv
from .fast_shanten import offline_acceleration
from .rules import ProfitRulesConfig


PUBLIC_FIELDS = ('hand', 'melds', 'opponent_melds', 'discards', 'river',
                 'dingque_suit', 'dingque_suits', 'won_players', 'remaining_tiles',
                 'my_index', 'is_my_turn', 'drawn_tile', 'pending_tile',
                 'pending_source', 'last_discard_player', 'pending_kind',
                 'passed_win_values', 'has_drawn', 'discard_history_current_hand_verified',
                 'discard_history_verified_seats', 'root_context', 'win_offer')
DEFAULT_DATA = Path(__file__).resolve().parents[1] / 'diagnostics/20261114-all-friend'
SCOPE = 'experimental_public_root_unknown_tile_sampling_not_historical_counterfactual'


class RootRejected(ValueError):
    def __init__(self, reason, detail=''):
        self.reason = reason
        super().__init__(reason + (': ' + str(detail) if detail else ''))


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def public_input_sha(case,include_verification=False):
    verification={'discard_history_current_hand_verified','discard_history_verified_seats'}
    s={k:copy.deepcopy(case['observation'][k]) for k in PUBLIC_FIELDS
       if k in case['observation'] and (include_verification or k not in verification)}
    return _digest({'observation':s,'available':list(case.get('available',[]))})


def _seat(values, seat, default=None):
    if isinstance(values, list):
        return values[seat] if seat < len(values) else default
    return (values or {}).get(str(seat), (values or {}).get(seat, default))


def _tile(value):
    if not isinstance(value, dict) or type(value.get('suit')) is not int or type(value.get('rank')) is not int:
        raise RootRejected('invalid_tile', value)
    if value['suit'] not in (0, 1, 2) or not 1 <= value['rank'] <= 9:
        raise RootRejected('invalid_tile', value)
    return value['suit'] * 9 + value['rank'] - 1


def sample_conditioned_unknown(unknown,sizes,cleared,rng):
    """Exact uniform physical-copy allocation given public cleared suits.

    Completion counts condition early seat choices on every later constrained
    seat. Sampling each seat greedily or repeatedly shuffling until accepted
    would respectively bias assignments or have very low acceptance.
    """
    pools=[[t for t in unknown if t//9==s] for s in range(3)]
    seats=sorted(cleared)
    if any(p not in sizes or cleared[p] not in (0,1,2) for p in seats):raise ValueError('invalid cleared-seat constraints')
    def choices(i,counts):
        seat=seats[i];a,b=[s for s in range(3) if s!=cleared[seat]];n=sizes[seat]
        for na in range(max(0,n-counts[b]),min(n,counts[a])+1):
            nb=n-na;rest=list(counts);rest[a]-=na;rest[b]-=nb
            yield a,b,na,nb,tuple(rest),math.comb(counts[a],na)*math.comb(counts[b],nb)
    @lru_cache(None)
    def ways(i,counts):
        if i==len(seats):return 1
        return sum(weight*ways(i+1,rest) for _,_,_,_,rest,weight in choices(i,counts))
    counts=tuple(map(len,pools))
    if not ways(0,counts):raise RootRejected('clearance_assignment_infeasible')
    hands={}
    for i,seat in enumerate(seats):
        draw=rng.randrange(ways(i,counts))
        for a,b,na,nb,rest,weight in choices(i,counts):
            mass=weight*ways(i+1,rest)
            if draw<mass:break
            draw-=mass
        picked=[]
        for suit,n in ((a,na),(b,nb)):
            selected=rng.sample(pools[suit],n);picked.extend(selected)
            for t in selected:pools[suit].remove(t)
        hands[seat]=sorted(picked);counts=rest
    free=[t for pool in pools for t in pool];rng.shuffle(free)
    for seat,n in sorted(sizes.items()):
        if seat not in hands:hands[seat]=sorted(free[:n]);del free[:n]
    return hands,free


def load_cases(directory=DEFAULT_DATA, group_splits=None):
    """Join public roots to tags and group identity, never outcomes or actions.

    Default split is by entire chronological room session: F01/F02 train,
    F03 validation, F04 test. Every observation from one hand/session stays put.
    Outcome-bearing audit sections are discarded; only group_id/hands are used.
    """
    directory = Path(directory)
    group_splits = group_splits or {'F01': 'train', 'F02': 'train', 'F03': 'validation', 'F04': 'test'}
    audit = json.loads((directory / 'audit.json').read_text(encoding='utf8'))
    groups = {}
    for group in audit['groups']:
        name = group['group_id']
        if group_splits.get(name) not in ('train', 'validation', 'test'):
            raise ValueError('unassigned group: ' + name)
        for hand in group['hands']:
            if hand in groups:
                raise ValueError('hand in multiple groups: ' + hand)
            groups[hand] = name
    tags = {r['case_id']: r.get('tags', []) for r in
            map(json.loads, (directory / 'training_key_cases.jsonl').read_text(encoding='utf8').splitlines())}
    result = []; seen = set()
    for row in map(json.loads, (directory / 'training_observations.jsonl').read_text(encoding='utf8').splitlines()):
        if row['case_id'] in seen:
            raise ValueError('duplicate public case')
        seen.add(row['case_id'])
        group = groups.get(row['hand_id'])
        if group is None:
            raise ValueError('ungrouped hand: ' + row['hand_id'])
        obs = row['observation']
        result.append({'case_id': row['case_id'], 'hand_id': row['hand_id'],
                       'group_id': group, 'split': group_splits[group],
                       'tags': list(tags.get(row['case_id'], [])),
                       'time': row.get('time'), 'source': copy.deepcopy(row.get('source')),
                       'available': list(row['available']),
                       'observation': {k: copy.deepcopy(obs[k]) for k in PUBLIC_FIELDS if k in obs}})
    return result


def sample_root(case, seed, rules=None, *, env_class=None, allow_meld_response=False, winner_kinds=None):
    """Return env, hero, metadata after exact public-inventory validation.

    Opponents (including inactive winners) receive 13 - 3*meld_count unknown
    concealed tiles. This prior only enforces public physical inventory; it is
    not conditioned on unobserved past winning shapes, discards or strategies.
    An inconsistent wall count is refused, never repaired. Known historical
    rivers are rebuilt from discards minus publicly claimed meld tiles.
    """
    if type(seed) is not int:
        raise ValueError('integer sampling seed required')
    rules = ProfitRulesConfig(**rules) if isinstance(rules, dict) else rules or ProfitRulesConfig()
    if not isinstance(rules, ProfitRulesConfig):
        raise ValueError('explicit profit rules required')
    s = {k: copy.deepcopy(case['observation'][k]) for k in PUBLIC_FIELDS if k in case['observation']}
    hero = s.get('my_index')
    if type(hero) is not int or not 0 <= hero < 4:
        raise RootRejected('invalid_hero')
    offered = any(k in case.get('available', []) for k in ('hu', 'zimo'))
    own_turn = s.get('is_my_turn') is True
    if not own_turn:
        if not offered and not (allow_meld_response and any(k in case.get('available',[]) for k in ('peng','gang'))):
            raise RootRejected('unsupported_non_actor_root')
        if s.get('pending_tile') is None:
            raise RootRejected('missing_pending_tile')
        source = s.get('pending_source', s.get('last_discard_player'))
        if type(source) is not int or not 0 <= source < 4 or source == hero:
            raise RootRejected('missing_pending_source')
        if s.get('pending_kind', 'discard') != 'discard':
            raise RootRejected('unsupported_pending_kind')
    else:
        source = None
    winners = s.get('won_players', [])
    if (not isinstance(winners, list) or len(set(winners)) != len(winners)
            or any(type(p) is not int or not 0 <= p < 4 for p in winners) or hero in winners or len(winners) >= 3):
        raise RootRejected('invalid_winners')
    if source in winners:
        raise RootRejected('inactive_pending_source')
    dingque = [_seat(s.get('dingque_suits'), p) for p in range(4)]
    if dingque[hero] is None:
        dingque[hero] = s.get('dingque_suit')
    if any(type(v) is not int or v not in (0, 1, 2) for v in dingque):
        raise RootRejected('incomplete_dingque')
    wall_count = s.get('remaining_tiles')
    if type(wall_count) is not int or not 0 <= wall_count <= 55:
        raise RootRejected('invalid_wall_count')
    history = [[_tile(t) for t in _seat(s.get('discards'), p, [])] for p in range(4)]
    rivers = copy.deepcopy(history)
    melds = [[] for _ in range(4)]; kinds = [[] for _ in range(4)]
    for p in range(4):
        values = s.get('melds', []) if p == hero else _seat(s.get('opponent_melds'), p, [])
        if len(values) > 4:
            raise RootRejected('invalid_meld_count')
        for m in values:
            if not isinstance(m, dict):
                raise RootRejected('missing_meld_provenance')
            cards = [_tile(t) for t in m.get('tiles', [])]
            kind = 'peng' if m.get('type') == 'peng' else m.get('gang_kind', m.get('kind'))
            if kind not in ('peng', 'ming', 'bu', 'an'):
                raise RootRejected('unknown_kong_kind')
            if len(cards) != (3 if kind == 'peng' else 4) or len(set(cards)) != 1:
                raise RootRejected('invalid_meld')
            if kind != 'an':
                origin = m.get('from_who')
                if type(origin) is not int or not 0 <= origin < 4 or origin == p:
                    raise RootRejected('missing_meld_provenance')
                if cards[0] not in rivers[origin]:
                    raise RootRejected('claimed_tile_absent_from_history')
                rivers[origin].remove(cards[0])
            melds[p].append(cards); kinds[p].append(kind)
    if 'river' not in s or Counter(t for r in rivers for t in r) != Counter(_tile(t) for t in s['river']):
        raise RootRejected('river_history_mismatch')
    own_hand = sorted(_tile(t) for t in s.get('hand', []))
    expected = 13 - 3 * len(melds[hero]) + int(own_turn)
    if len(own_hand) != expected:
        raise RootRejected('hero_hand_count_mismatch', f'{len(own_hand)} != {expected}')
    tile_known=s.get('drawn_tile') is not None
    phase=s.get('has_drawn')
    if phase is not None and type(phase) is not bool:
        raise RootRejected('invalid_draw_phase')
    if phase is False and tile_known:
        raise RootRejected('conflicting_draw_phase')
    drawn=phase if phase is not None else tile_known
    if (tile_known and (not own_turn or _tile(s['drawn_tile']) not in own_hand)) or (drawn and not own_turn):
        raise RootRejected('invalid_drawn_tile')
    if own_turn and offered and not drawn:
        raise RootRejected('missing_drawn_tile_for_selfdraw')
    fixed = own_hand + [t for r in rivers for t in r] + [t for ms in melds for m in ms for t in m]
    counts = Counter(fixed)
    if any(v > 4 for v in counts.values()):
        raise RootRejected('public_tile_overflow')
    unknown = [t for t in range(27) for _ in range(4 - counts[t])]
    sizes = [13 - 3 * len(ms) for ms in melds]
    if winner_kinds is not None:
        if set(winner_kinds)!=set(winners) or any(v not in ('hu','zimo') for v in winner_kinds.values()):
            raise RootRejected('invalid_winner_inventory')
        for p in winners:sizes[p]+=int(winner_kinds[p]=='zimo')
    needed = sum(sizes[p] for p in range(4) if p != hero) + wall_count
    if len(unknown) != needed:
        raise RootRejected('wall_count_mismatch', f'unknown={len(unknown)}, required={needed}')
    if rules.passed_win != 'none' and (not isinstance(s.get('passed_win_values'), list) or len(s['passed_win_values']) != 4):
        raise RootRejected('unknown_historical_pass_locks')
    trusted=s.get('discard_history_current_hand_verified') is True
    verified_seats=s.get('discard_history_verified_seats',[])
    if (not isinstance(verified_seats,list) or len(set(verified_seats))!=len(verified_seats)
            or any(type(p) is not int or not 0<=p<4 for p in verified_seats)):
        raise RootRejected('invalid_verified_history_seats')
    trusted_seats=set(range(4)) if trusted else set(verified_seats)
    evidence=[]
    for p in range(4):
        if p==hero:continue
        if p in winners:
            evidence.append({'seat':p,'confirmed_lack_suit':dingque[p],
                'basis':'public winner must satisfy declared-lack clearance; winning shape still unconditioned'})
        elif p in trusted_seats:
            proof=next((t for t in history[p] if t//9!=dingque[p]),None)
            if proof is not None:
                evidence.append({'seat':p,'confirmed_lack_suit':dingque[p],'non_lack_discard':proof,
                                 'basis':'verified current-hand non-lack discard; stable13-equivalent concealed count'})
    rng = random.Random(seed)
    sampled,wall=sample_conditioned_unknown(unknown,{p:sizes[p] for p in range(4) if p!=hero},
        {row['seat']:dingque[row['seat']] for row in evidence},rng)
    env = (env_class or BloodBattleEnv)(seed, rules)
    env.hands = [[] for _ in range(4)]; env.hands[hero] = own_hand
    for p in range(4):
        if p != hero:
            env.hands[p] = sampled[p]
    env.wall = wall
    env.melds = melds; env.meld_kinds = kinds
    env.discards = rivers; env.discard_history = history; env.dingque = dingque
    env.winners = list(winners); env.current_player = hero
    env.stage = 'discard' if own_turn else 'hu_response'; env.drawn = drawn
    env.scores = [0] * 4; env.ledger = []; env.events = []
    env.responses = []; env.pending = None; env.ron_winners = []
    env.last_kong = None; env.kong_payments = []
    env.passed_win_values = list(s.get('passed_win_values') or [None] * 4)
    if not own_turn:
        incoming = _tile(s['pending_tile'])
        if not rivers[source] or rivers[source][-1] != incoming:
            raise RootRejected('pending_tile_not_at_source_river_tail')
        env.pending = {'source': source, 'tile': incoming, 'kind': 'discard'}
        order = [(source + i) % 4 for i in range(1, 4)]
        if not offered and allow_meld_response:
            if not env._peng_response_allowed(hero,incoming):raise RootRejected('declared_meld_response_illegal')
            env.stage='meld_response'
            env.responses=[p for p in order[order.index(hero)+1:] if env._peng_response_allowed(p,incoming)]
        else:
            if not env._ron_allowed(hero, incoming):raise RootRejected('declared_hu_illegal')
            env.responses = [p for p in order[order.index(hero) + 1:]
                             if p not in winners and env._ron_allowed(p, incoming)]
    if own_turn and offered and {'type': 'zimo'} not in env.legal_actions():
        raise RootRejected('declared_selfdraw_illegal')
    env.assert_invariants()
    metadata = {k: case.get(k) for k in ('case_id', 'hand_id', 'group_id', 'split')}
    metadata.update(public_sha256=_digest({'observation': s, 'available': case.get('available', [])}),
                    seed=seed, unknown_assignment=('uniform_physical_conditioned_on_verified_clearance_dp_v2' if evidence else 'uniform_without_replacement'),
                    sampler_version='public-copy-allocation-clearance-dp-v2',
                    discard_history_current_hand_verified=trusted,public_clearance_evidence=evidence,
                    discard_history_verified_seats=sorted(trusted_seats),
                    hidden_lack_suit_history_conditioned=bool(evidence),
                    initial_scores='zero_continuation_ledger', scope=SCOPE,
                    historical_counterfactual_verified=False,
                    latent_winning_hands_conditioned=False, historical_kong_refunds_reconstructed=False,
                    sampler_caveats=['inactive winners are inventory-only latent hands',
                                     'past score transfers and refunds excluded',
                                     'past opponent strategy and pass history unobserved',
                                     ('verified current-hand non-lack discards constrain only explicitly verified stable opponents' if trusted_seats else
                                      'discard provenance not verified: no lack-suit clearance conditioning; worlds may violate actual clearing history')])
    return env, hero, metadata


def coverage(cases, rules=None):
    accepted = []; rejected = []; counts = Counter(); hu_counts = Counter(); splits = {}
    for c in cases:
        hu = 'legal_hu_choice' in c.get('tags', [])
        split = splits.setdefault(c['split'], {'total': 0, 'accepted': 0, 'legal_hu_total': 0, 'legal_hu_accepted': 0})
        split['total'] += 1; split['legal_hu_total'] += int(hu)
        try:
            _, _, meta = sample_root(c, 0, rules)
            accepted.append(meta); split['accepted'] += 1; split['legal_hu_accepted'] += int(hu)
        except RootRejected as exc:
            counts[exc.reason] += 1
            if hu: hu_counts[exc.reason] += 1
            rejected.append({'case_id': c['case_id'], 'hand_id': c['hand_id'], 'split': c['split'],
                             'reason': exc.reason, 'detail': str(exc), 'legal_hu': hu})
    return {'scope': SCOPE, 'total_cases': len(cases), 'accepted': len(accepted), 'rejected': len(rejected),
            'accepted_roots': accepted, 'rejected_roots': rejected, 'rejected_reasons': dict(counts),
            'by_split': splits, 'used_future_outcomes_as_input': False,
            'legal_hu': {'total': sum(s['legal_hu_total'] for s in splits.values()),
                         'accepted': sum(s['legal_hu_accepted'] for s in splits.values()),
                         'rejected_reasons': dict(hu_counts),
                         'by_split': {k: {'total': s['legal_hu_total'], 'accepted': s['legal_hu_accepted']} for k, s in splits.items()}}}


def play_root(model, case, seed, training=False, max_steps=2000, root_choice=None):
    """Continue a sampled root; an optional forced first choice is evaluation only.

    Returns (complete continuation game, public policy trajectory). Rewards
    never include frozen historical outcomes. Records from forced intervention
    branches must not be used for on-policy actor updates.
    """
    from . import profit_runner as R
    if training and case.get('split') != 'train':
        raise ValueError('heldout roots cannot train')
    if root_choice not in (None, 'accept', 'decline'):
        raise ValueError('invalid root choice')
    if training and root_choice is not None:
        raise ValueError('forced root choices cannot be used for training')
    env, hero, metadata = sample_root(case, seed, ProfitRulesConfig(**model['rules']))
    rng = random.Random(seed * 1009 + hero * 9176 + 733)
    records = []; stats = Counter(); offers = []; steps = 0; first = None
    with offline_acceleration():
        while not env.terminal:
            if steps >= max_steps:
                raise ValueError('truncated root continuation')
            action, record, teacher, obs = R._decision(env, model, hero, rng, training)
            if steps == 0 and root_choice is not None:
                choices = [i for i, a in enumerate(env.legal_actions())
                           if (a['type'] in ('hu', 'zimo')) == (root_choice == 'accept')]
                if not choices or not obs['state'].get('win_offer'):
                    raise ValueError('root is not a win choice')
                index = max(choices, key=lambda i: record['probs'][i])
                action = env.legal_actions()[index]
                record['chosen'] = index
            if steps == 0: first = copy.deepcopy(action)
            if record is not None:
                records.append(record); R._count(stats, action, record, teacher, obs)
                if obs['state'].get('win_offer'):
                    offers.append({'step': steps, 'offer': copy.deepcopy(obs['state']['win_offer']),
                                   'action': copy.deepcopy(action), 'score_before': env.scores[hero]})
            env.step(action); env.assert_invariants(); steps += 1
        game = R._summary(env, seed, hero, steps, stats)
    for offer in offers:
        offer['realized_continuation_net'] = game['scores'][hero] - offer['score_before']
    game.update(root_metadata=metadata, root_action=first, win_decisions=offers, win_comparisons=[],
                scope=SCOPE, intervention=root_choice, on_policy=root_choice is None,
                historical_counterfactual_verified=False)
    R.validate_game(game, records, seed, hero, model, max_steps)
    return game, records


def train_roots(model, cases, episodes=16, seed_start=71000, batch_size=8,
                learning_rate=.005, dual_rate=.1, output=None, max_steps=2000,
                root_scope='win_choice', workers=1):
    """On-policy continuation updates from accepted training-session win roots.

    Unlike stress interventions, every recorded action is sampled by P.choose.
    No historical action is a positive label and no historical score is a target.
    These conditional root episodes have separate metadata/counts from random
    full-game training and cannot establish global 80%/30% or +250 achievement.
    """
    from . import profit_policy as P, profit_runner as R
    if root_scope not in ('win_choice', 'all'): raise ValueError('invalid root scope')
    for value in (episodes, batch_size, max_steps, workers):
        if type(value) is not int or value < 1: raise ValueError('positive episode/batch/step counts required')
    if not math.isfinite(learning_rate) or learning_rate <= 0 or not math.isfinite(dual_rate) or not 0 < dual_rate <= 10:
        raise ValueError('invalid learning rates')
    path = Path(output) if output is not None else None
    journal = path.with_suffix('.games.jsonl') if path else None
    if path and (path.exists() or journal.exists()): raise ValueError('versioned curriculum output already exists')
    rules = ProfitRulesConfig(**model['rules'])
    roots = []; refused = []
    for case in cases:
        if case.get('split') != 'train':
            continue
        if root_scope == 'win_choice' and not any(k in case.get('available', []) for k in ('hu', 'zimo')):
            continue
        try:
            _, _, meta = sample_root(case, 0, rules)
            roots.append((case, meta))
        except RootRejected as exc:
            refused.append({'case_id': case['case_id'], 'reason': exc.reason})
    if not roots: raise ValueError('no accepted training roots')
    seeds = list(range(seed_start, seed_start + episodes))
    R._partition(model, 'train', seeds)
    previous = model['training'].get('real_case_curriculum', {})
    if set(seeds) & (set(previous.get('seeds', [])) | set(model['training']['train_seeds'])):
        raise ValueError('curriculum seed reuse')
    source = R.source_fingerprint()
    adapter_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    data_sha = _digest([{k: meta[k] for k in ('case_id', 'hand_id', 'group_id', 'split', 'public_sha256')}
                        for _, meta in roots])
    if previous and (previous['source_sha256'] != source or previous['adapter_sha256'] != adapter_sha
                     or previous.get('root_scope') != root_scope
                     or previous['public_training_roots_sha256'] != data_sha):
        raise ValueError('curriculum source or root cohort changed; start a new experiment')
    proposed = copy.deepcopy(model)
    initial = copy.deepcopy(model); win_rows = []; policy_stats = Counter()
    total = previous.get('accepted_continuations', 0)
    consumed = list(previous.get('seeds', []))
    root_counts = Counter(previous.get('continuations_by_root', {}))
    # Every complete traversal covers every root exactly once. Repetitions use
    # independent hidden-tile seeds, never inflate the count of real roots.
    order = list(range(len(roots))); random.Random(seed_start ^ 918733).shuffle(order)
    for offset in range(0, episodes, batch_size):
        frozen = copy.deepcopy(proposed); results = []
        tasks = []
        for step, seed in enumerate(seeds[offset:offset + batch_size], offset):
            case, _ = roots[order[step % len(roots)]]
            tasks.append((frozen, case, seed, max_steps))
        if workers > 1:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                results = list(pool.map(_root_episode, tasks))
        else:
            results = list(map(_root_episode, tasks))
        if source != R.source_fingerprint() or adapter_sha != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
            raise ValueError('source changed during root training')
        state, metrics = P.update_constraints(frozen['constraints'], [g for g, _ in results], dual_rate)
        proposed = copy.deepcopy(frozen)
        norm = P.update(proposed, [(records, g['scores'][g['candidate_seat']],
                                  int(g['hu'][g['candidate_seat']] > 0), int(g['dealin'][g['candidate_seat']] > 0))
                                 for g, records in results], learning_rate)
        proposed['constraints'] = state
        consumed.extend(g['seed'] for g, _ in results); total += len(results)
        root_counts.update(g['root_metadata']['case_id'] for g, _ in results)
        for game, records in results:
            policy_stats.update(game['policy_stats'])
            win_rows.extend(r for r in records if r.get('has_win_offer'))
        proposed['training']['source_sha256'] = source
        proposed['training']['real_case_curriculum'] = {
            'scope': SCOPE, 'accepted_continuations': total, 'seeds': consumed,
            'root_ids': [case['case_id'] for case, _ in roots], 'root_scope': root_scope,
            'continuations_by_root': dict(root_counts),
            'hand_ids': sorted({case['hand_id'] for case, _ in roots}),
            'training_groups': sorted({case['group_id'] for case, _ in roots}),
            'public_training_roots_sha256': data_sha, 'source_sha256': source,
            'adapter_sha256': adapter_sha, 'root_rejections': refused,
            'historical_counterfactual_verified': False, 'used_future_outcomes_as_input': False,
            'objective': 'sampled complete continuation net ledger plus hu/dealin dual constraints',
            'conditional_root_metrics_do_not_certify_global_targets': True,
            'last_batch': metrics, 'max_gradient_norm': float(norm), 'workers': workers,
            'policy_stats': dict(policy_stats),
            'actor_parameter_change_norm': math.sqrt(sum(float(((v-initial['params'][k])**2).sum())
                                                         for k, v in proposed['params'].items() if k.startswith('actor_'))),
            'critic_parameter_change_norm': math.sqrt(sum(float(((v-initial['params'][k])**2).sum())
                                                          for k, v in proposed['params'].items() if k.startswith('value_'))),
            'win_policy_change': R._win_policy_change(initial, proposed, win_rows) if hasattr(R, '_win_policy_change') else None,
        }
        if source != R.source_fingerprint() or adapter_sha != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
            raise ValueError('source changed before root checkpoint commit')
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            with journal.open('a', encoding='utf8') as stream:
                for game, _ in results:
                    stream.write(json.dumps(game, ensure_ascii=False, allow_nan=False) + '\n')
            P.save_model(proposed, path)
        print(json.dumps({'root_training_continuations': total, 'roots': len(roots), 'batch': metrics}), flush=True)
    return proposed


def _root_episode(task):
    model, case, seed, max_steps = task
    return play_root(model, case, seed, training=True, max_steps=max_steps)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('coverage', 'stress', 'train'))
    parser.add_argument('--data', default=str(DEFAULT_DATA))
    parser.add_argument('--output', required=True)
    parser.add_argument('--model')
    parser.add_argument('--samples', type=int, default=2)
    parser.add_argument('--episodes', type=int, default=16)
    parser.add_argument('--batch-size', type=int, default=8)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--root-scope', choices=('win_choice', 'all'), default='win_choice')
    parser.add_argument('--seed-start', type=int, default=71000)
    parser.add_argument('--split', choices=('train', 'validation', 'test'), default='train')
    args = parser.parse_args()
    cases = load_cases(args.data)
    from . import profit_policy as P
    model = P.load_model(args.model) if args.model else P.new_model(ProfitRulesConfig(), scope=args.root_scope)
    if args.command == 'train':
        train_roots(model, cases, episodes=args.episodes, seed_start=args.seed_start,
                    batch_size=args.batch_size, root_scope=args.root_scope, output=args.output, workers=args.workers)
        return
    report = coverage(cases, ProfitRulesConfig(**model['rules']))
    if args.command == 'stress':
        if args.samples < 1: raise ValueError('samples must be positive')
        allowed = {c['case_id'] for c in report['accepted_roots']}
        roots = [c for c in cases if c['case_id'] in allowed and c['split'] == args.split and 'legal_hu_choice' in c['tags']]
        pairs = []; errors = []
        for c in roots:
            for i in range(args.samples):
                seed = args.seed_start + i
                try:
                    accept, _ = play_root(model, c, seed, root_choice='accept')
                    decline, _ = play_root(model, c, seed, root_choice='decline')
                    hero = accept['candidate_seat']
                    pairs.append({'case_id': c['case_id'], 'seed': seed, 'accept': accept, 'decline': decline,
                                  'decline_minus_accept': decline['scores'][hero] - accept['scores'][hero]})
                    print(json.dumps({'case_id': c['case_id'], 'sample': i + 1, 'pairs': len(pairs)}), flush=True)
                except Exception as exc:
                    errors.append({'case_id': c['case_id'], 'seed': seed, 'error': str(exc)})
        report.update(stress={'split': args.split, 'roots': len(roots), 'pairs': pairs, 'errors': errors,
                              'scope': 'paired sampled hidden worlds; evaluation interventions, never supervised labels',
                              'model_fingerprint': P.fingerprint(model), 'valid': bool(pairs) and not errors,
                              'independent_real_roots': len(roots), 'root_repetitions_are_not_independent_historical_games': True})
    path = Path(args.output)
    if path.exists(): raise ValueError('versioned output already exists')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')
    print(json.dumps({k: report[k] for k in ('total_cases', 'accepted', 'rejected', 'legal_hu')}, ensure_ascii=False))


if __name__ == '__main__':
    main()

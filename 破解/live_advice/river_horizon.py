"""Public own-draw discard comparison. All modeled branches share one board."""
from collections import Counter
from functools import lru_cache
from itertools import combinations
from time import monotonic

from live_advice.public_wall import snapshot_wall
from srv.tile_state import tile_code


VERSION = 'public-river-three-draw-v3'
SCENARIOS = ('neutral', 'retention', 'higher_loss')


class BudgetExpired(Exception):
    pass


def _weights(stock, weights):
    values = [n * w for n, w in zip(stock, weights)]
    total = sum(values)
    return tuple(x / total for x in values)


def _board_model(state, stock, profiles):
    """Soft relative holding/release odds, anchored separately to each seat."""
    from infer import _sequence_companions
    from strategy_value import _public_meld_value

    holdings, risks, sequences, losses = {}, {}, {}, {}
    for seat, profile in profiles.items():
        meld_value = _public_meld_value(state, seat)
        per_code = dict(profile['waits'])
        holds, hazard, loss = [], [], []
        sequences[seat] = {}
        for code, copies in enumerate(stock):
            suit = code // 9
            matching = profile['main_suit'] == suit
            lack = profile['dingque'] == suit
            pairs = [] if lack or meld_value['single_pair_wait'] else [
                pair for _, pair in _sequence_companions(code) if all(stock[c] for c in pair)]
            sequences[seat][code] = pairs
            # A tile can still be held while the player clears their lack suit.
            # Previously discarding it reduces retention odds but never proves safety.
            hold = (1 + sum(min(stock[c] for c in pair) for pair in pairs) / 8
                    + max(0, copies - 1) / 8)
            if matching:
                hold *= 1 + profile['main_conf']
            if code in profile['river']:
                hold *= .8
            holds.append(.5 if lack else hold)
            possible = not lack and bool(copies or pairs)
            hazard.append(per_code.get(code, 0.) if possible else 0.)
            flush_possible = all(s == suit for s in meld_value['public_suits'])
            flush_factor = 1 + 3 * profile['main_conf'] if matching and flush_possible else 1
            loss.append(meld_value['root_factor'] * meld_value['all_triplets_factor'] * flush_factor)
        holdings[seat], risks[seat], losses[seat] = holds, hazard, loss
    return holdings, risks, sequences, losses


def _source_weights(stock, holdings, capacities, wall_tiles, adjusted):
    """Match each tile's unseen stock and each seat's concealed size by IPF."""
    seats = list(holdings)
    capacities = [wall_tiles] + [capacities[s] for s in seats]
    if not adjusted:
        neutral = _weights(stock, [1.] * 27)
        return neutral, {s: neutral for s in seats}
    rows = [[1.] + [holdings[s][c] for s in seats] for c in range(27)]
    for _ in range(12):
        for row, n in zip(rows, stock):
            scale = n / sum(row) if n else 0.
            for j in range(4):
                row[j] *= scale
        scales = [target / sum(row[j] for row in rows) if target else 0.
                  for j, target in enumerate(capacities)]
        for row in rows:
            for j, scale in enumerate(scales):
                row[j] *= scale
    draw = tuple(row[0] / wall_tiles for row in rows)
    # The offer model only considers a freshly drawn tile discarded by its
    # recipient. A retained draw is a miss; an unknown older tile is not
    # credited as an extra winning opportunity.
    releases = {s: tuple(p / (1 + h) for p, h in zip(draw, holdings[s])) for s in seats}
    return draw, releases


def compare(state, hand, meld_k, candidates, deadline, *, wall_range=None, horizon=2):
    """Evaluate all supplied legal ready/one-away choices, or return no ranking.

    Scores use modeled payment multipliers per base stake. Danger weights and
    conditional releases are heuristic; ranks are accompanied by sensitivity
    scenarios. No opponents' hidden tiles or future game messages are accepted.
    """
    import decision_value as V
    import infer as I
    import mj_engine as E
    from public_feasibility import inventory_evidence

    def fail(reason):
        return dict(complete=False, reason=reason, candidates={})

    def check():
        if monotonic() >= deadline:
            raise BudgetExpired

    try:
        check()
        if type(horizon) is not int or horizon not in (2, 3):
            return fail('unsupported_horizon')
        board = snapshot_wall(state) if wall_range is None else None
        if board is None and wall_range is None:
            return fail('two_complete_four_player_cycles_unavailable')
        me = state['my_index']
        ordered = [(me + step) % 4 for step in (1, 2, 3)]
        retired = set(state['won_players'])
        seats = [s for s in ordered if s not in retired]
        if board:
            lower = remaining = board['tiles']
        else:
            lower, remaining = wall_range
            if type(lower) is not int or type(remaining) is not int or not 0 <= lower <= remaining <= 55:
                return fail('invalid_wall_range')
        if lower < horizon * (len(seats) + 1):
            return fail('complete_cycles_unavailable' if horizon == 3 else 'two_complete_cycles_unavailable')
        if (horizon == 3 and (state.get('room_options') or {}).get('byBiHuAtFourCard') == 1
                and lower - 3 * (len(seats) + 1) <= 4):
            return fail('mandatory_win_boundary')
        hand = list(hand)
        if (Counter(hand) != Counter(map(tile_code, state['hand']))
                or meld_k != len(state['melds'])):
            return fail('hand_mismatch')
        lack = state.get('dingque_suit')
        lacks = state.get('dingque_suits') or {}
        if any(type(lacks.get(str(s), lacks.get(s))) is not int
               or lacks.get(str(s), lacks.get(s)) not in range(3) for s in range(4)):
            return fail('unknown_lack')
        if lack != lacks.get(str(me), lacks.get(me)):
            return fail('own_lack_mismatch')
        choices = sorted(set(candidates))
        forced = {c for c in hand if c // 9 == lack}
        if not choices or not set(choices) <= (forced or set(hand)):
            return fail('illegal_candidate')
        evidence = inventory_evidence(state)
        if not evidence['verified']:
            return fail('incomplete_inventory')
        stock = tuple(4 - evidence['counts'].get(c, 0) for c in range(27))
        obs = dict(state, remaining_tiles=remaining)
        profiles = I.infer_all(obs, me)
        if set(profiles) != set(seats):
            return fail('incomplete_seats')
        profiles.update({s: I.seat_profile(obs, s, me) for s in retired})
        capacities = {s: 13 - 3 * profiles[s]['n_melds'] for s in ordered}
        # The inventory ceiling assumes all retirees hold a 13-equivalent
        # hand. Tightening the wall bound does not remove their extra tiles.
        wall_without_retired_draws = sum(stock) - sum(capacities.values())
        if remaining > wall_without_retired_draws or lower < wall_without_retired_draws - len(retired):
            return fail('inconsistent_inventory')
        if board:
            scenarios = [(name, board['tiles'], ()) for name in SCENARIOS]
        else:
            scenarios = [
                (f'{wall}:{"-".join(map(str, extra))}:{name}', wall, extra)
                for wall in range(lower, remaining + 1)
                for extra in combinations(sorted(retired), wall_without_retired_draws - wall)
                for name in SCENARIOS
            ]
        representative = next(key for key, wall, _ in scenarios
                              if wall == remaining and key.rsplit(':', 1)[-1] == 'retention')
        rules = V.room_limit(obs)
        known_scoring = bool(rules and rules['zimo_mode'] == 'add_fan')
        cap = rules['multiplier_cap'] if known_scoring else float('inf')
        self_multiplier = 2 if known_scoring else 1

        @lru_cache(None)
        def model(draw, wall, extra):
            check()
            updated = list(stock)
            if draw >= 0:
                updated[draw] -= 1
                wall -= 1
            holds, hazards, seqs, losses = _board_model(obs, updated, profiles)
            caps = {s: n + (s in extra) for s, n in capacities.items()}
            if wall_range is not None:
                for s in retired:
                    holds[s] = [v * .05 if c // 9 == profiles[s]['dingque'] else v
                                for c, v in enumerate(holds[s])]
            outputs = []
            for adjusted in (False, True):
                wall_weights, releases = _source_weights(updated, holds, caps, wall, adjusted)
                if not adjusted:
                    releases = {s: tuple(p * .5 for p in wall_weights) for s in seats}
                outputs.append((wall_weights, releases))
            risk = tuple(sum(hazards[s][c] * min(cap, losses[s][c]) for s in seats)
                         for c in range(27))
            rival = {s: tuple((hazards[s][c], min(cap, self_multiplier * losses[s][c]))
                              for c in range(27)) for s in seats} if wall_range is not None else None
            return outputs, risk, seqs, rival

        @lru_cache(None)
        def waits(rest, drawn, second_draw=-1):
            check()
            if E.xiangting(list(rest), meld_k) != 0:
                return {}
            known = dict(evidence['counts'])
            for tile in (drawn, second_draw):
                if tile >= 0:
                    known[tile] = known.get(tile, 0) + 1
            return V.live_waits(list(rest), meld_k, obs, known)

        def offers(winning, releases, draw_weights, rival, pressure):
            if not pressure:
                survive, value = 1., 0.
                for seat in seats:
                    probs = releases[seat]
                    value += survive * sum(probs[c] * min(cap, x['fan']) for c, x in winning.items())
                    survive *= 1 - sum(probs[c] for c in winning)
                return survive, value, 1 - survive, 0.
            survive, ron_value, ron_chance, rival_cost = 1., 0., 0., 0.
            for seat in seats:
                probs = releases[seat]
                wins = [(p * min(1., pressure * h), price)
                        for p, (h, price) in zip(draw_weights, rival[seat])]
                held = tuple(v[0] for v in wins)
                release = {c: probs[c] * (1 - held[c] / draw_weights[c])
                           if draw_weights[c] else probs[c] for c in winning}
                ron_value += survive * sum(release[c] * min(cap, x['fan']) for c, x in winning.items())
                hits = sum(release.values())
                ron_chance += survive * hits
                rival_cost += survive * sum(p * price for p, price in wins)
                survive *= max(0., 1 - hits - sum(held))
            return survive, ron_value, ron_chance, rival_cost

        def zimo(fan):
            return len(seats) * min(cap, self_multiplier * fan)

        @lru_cache(None)
        def third_options(held, draw, second_draw):
            check()
            allowed = {c for c in held if c // 9 == lack} or set(held)
            if E.xiangting(list(held), meld_k) > 0:
                return {tile:{} for tile in sorted(allowed)}
            result = {}
            for tile in sorted(allowed):
                after = list(held)
                after.remove(tile)
                result[tile] = waits(tuple(after), draw, second_draw)
            return result

        @lru_cache(None)
        def third_sources(draw, second_draw, wall, extra, biased):
            check()
            models, risks, _, rival = model(draw, wall, extra)
            previous_draws, previous_releases = models[int(biased)]
            # Withdraw the observed copy from the same allocation, preserving
            # per-seat retention ratios for the remaining public stock.
            count = stock[second_draw] - (draw == second_draw)
            retained = 1. - 1. / count
            total = 1. - previous_draws[second_draw] / count
            def conditioned(values):
                result = [p / total for p in values]
                result[second_draw] *= retained
                return result
            return conditioned(previous_draws), {
                seat:conditioned(values) for seat,values in previous_releases.items()
            }, risks, rival

        def third_cycle(after, draw, second_draw, wall, extra, biased, pressure, scale, current_waits):
            check()
            first, second = sorted((draw, second_draw))
            draws, releases, risks, rival = third_sources(draw, second_draw, wall, extra, biased)
            held = tuple(sorted(after + [second_draw]))
            if current_waits:
                # A miss can keep the same listening hand by discarding the
                # draw. Keep folding available without re-ranking every switch.
                allowed = {t for t in held if t//9 == lack} or set(held)
                legal = {t:{} for t in sorted(allowed)}
                legal[second_draw] = {t:w for t,w in current_waits.items() if draws[t]}
            else:
                legal = third_options(held, first, second)
            # Non-ready discards share zero winning income, so only their
            # lowest immediate exposure can win the one-cycle comparison.
            options = [(t,w) for t,w in legal.items() if w]
            misses = [t for t,w in legal.items() if not w]
            if misses:
                options.append((min(misses, key=risks.__getitem__), {}))
            best, score = None, float('-inf')
            for tile, winning in options:
                live, ron_cash, ron_chance, paid = offers(winning, releases, draws, rival, pressure)
                zimo_cash = live * sum(draws[t] * zimo(w['fan']) for t,w in winning.items())
                zimo_chance = live * sum(draws[t] for t in winning)
                net = ron_cash + zimo_cash - scale * risks[tile] - paid
                if net > score:
                    best = ron_cash, zimo_cash, ron_chance, zimo_chance, risks[tile], paid
                    score = net
            return best

        def continue_after_second(rest, draw, tile, targets, second, release2, rival,
                                  wall, extra, biased, pressure, scale):
            second_live, _, _, _ = offers(targets, release2, second, rival, pressure)
            after = rest + [draw]
            after.remove(tile)
            ron_cash = self_cash = self_win = ron = future_risk = rival_cost = 0.
            for second_draw, probability in enumerate(second):
                if (not probability or second_draw in targets
                        or stock[second_draw] <= (second_draw == draw)):
                    continue
                weight = second_live * probability
                r_cash, s_cash, r_chance, s_chance, risk3, paid3 = third_cycle(
                    after, draw, second_draw, wall, extra, biased, pressure, scale, targets)
                ron_cash += weight * r_cash
                self_cash += weight * s_cash
                ron += weight * r_chance
                self_win += weight * s_chance
                future_risk += weight * risk3
                rival_cost += weight * paid3
            return ron_cash, self_cash, self_win, ron, future_risk, rival_cost

        def credit_patterns(totals, winning, releases, draws, mass):
            """Attribute the selected branch's gross receipts to actual winning hands."""
            survival = mass
            for seat in seats:
                chance = releases[seat]
                for tile, win in winning.items():
                    totals[win['name']] += survival * chance[tile] * min(cap, win['fan'])
                survival *= 1 - sum(chance[tile] for tile in winning)
            for tile, win in winning.items():
                totals[win['name']] += survival * draws[tile] * zimo(win['fan'])

        candidates_out = {}
        for code in choices:
            check()
            rest = hand.copy()
            rest.remove(code)
            shanten = E.xiangting(rest, meld_k)
            if shanten not in (0, 1):
                return fail('outside_ready_or_one_away')
            direct = waits(tuple(sorted(rest)), -1) if shanten == 0 else {}
            metrics, branches, patterns = {}, [], Counter()
            # Consider every stocked draw, including draws that make no progress.
            destinations = {}
            for draw in range(27):
                check()
                if not stock[draw] or draw in direct:
                    continue
                drawn = rest + [draw]
                forced_next = {t for t in drawn if t // 9 == lack}
                legal_next = forced_next or set(drawn)
                # No win can follow a non-ready discard in the remaining one
                # draw, but folding on a safer tile still has modeled value.
                prepared = {t:{} for t in sorted(legal_next)}
                if E.xiangting(drawn, meld_k) <= 0:
                    for tile in sorted(legal_next):
                        check()
                        after = drawn.copy()
                        after.remove(tile)
                        targets = waits(tuple(sorted(after)), draw)
                        if targets:
                            prepared[tile] = targets
                destinations[draw] = prepared
            for scenario, wall, extra in scenarios:
                name = scenario.rsplit(':', 1)[-1]
                scale = 2 if name == 'higher_loss' else 1
                biased = name != 'neutral'
                pressure = (3 if name == 'higher_loss' else 1) if wall_range is not None else 0
                root_models, root_risk, sequences, rival = model(-1, wall, extra)
                draws, releases = root_models[int(biased)]
                survive, ron_cash, ron, rival_cost = offers(direct, releases, draws, rival, pressure)
                self_cash = self_win = future_risk = next_ready = third_value = 0.
                record_branch = scenario == representative
                if record_branch and direct and not pressure:
                    credit_patterns(patterns, direct, releases, draws, 1.)
                for draw, p in enumerate(draws):
                    check()
                    if not p:
                        continue
                    mass = p * survive
                    if draw in direct:
                        self_cash += mass * zimo(direct[draw]['fan'])
                        self_win += mass
                        continue
                    distributions, risk, _, rival = model(draw, wall, extra)
                    second, release2 = distributions[int(biased)]
                    options = []
                    for tile, targets in destinations[draw].items():
                        live, ron_value, p_ron, paid = offers(targets, release2, second, rival, pressure)
                        p_self = self_value = 0.
                        if targets:
                            p_self = live * sum(second[t] for t in targets)
                            self_value = live * sum(second[t] * zimo(x['fan']) for t, x in targets.items())
                        branch_net = ron_value + self_value - scale * risk[tile] - paid
                        options.append((branch_net, ron_value, self_value, p_self, p_ron,
                                        risk[tile], paid, tile, targets))
                    options.sort(key=lambda row: row[0], reverse=True)
                    best = options[0]
                    if horizon == 3:
                        # Compare the leading ready and not-ready routes where both exist.
                        runner_up = options[1] if len(options) > 1 else None
                        other = next((row for row in options[1:] if bool(row[-1]) != bool(best[-1])),
                                     runner_up)
                        third_scores = []
                        for row in (best, other):
                            if row is None:
                                continue
                            outcome = continue_after_second(
                                rest, draw, row[-2], row[-1], second, release2, rival,
                                wall, extra, biased, pressure, scale)
                            r, z, _, _, defence, payment = outcome
                            third_scores.append((row[0] + r + z - scale * defence - payment, row, outcome))
                        _, best, outcome = max(third_scores, key=lambda item: item[0])
                        r_cash, s_cash, s_chance, r_chance, risk3, paid3 = outcome
                        third_value += mass * (r_cash + s_cash)
                        ron_cash += mass * r_cash
                        self_cash += mass * s_cash
                        self_win += mass * s_chance
                        ron += mass * r_chance
                        future_risk += mass * risk3
                        rival_cost += mass * paid3
                    _, ron_value, self_value, p_self, p_ron, cost, paid, tile, targets = best
                    ron_cash += mass * ron_value
                    self_cash += mass * self_value
                    self_win += mass * p_self
                    ron += mass * p_ron
                    future_risk += mass * cost
                    rival_cost += mass * paid
                    if targets:
                        next_ready += mass
                    if record_branch and (targets or horizon == 3):
                        if targets and not pressure:
                            credit_patterns(patterns, targets, release2, second, mass)
                        branch = dict(draw=draw, next_discard=tile, waits=sorted(targets),
                                      next_discard_risk=cost)
                        if horizon == 3:
                            branch['next_discard_two_draws'] = options[0][-2]
                        branches.append(branch)
                risk_cost = scale * (root_risk[code] + future_risk)
                gross = ron_cash + self_cash
                metrics[scenario] = dict(net_value=gross-risk_cost-rival_cost, win_value=gross, risk_cost=risk_cost,
                                         ron_win_value=ron_cash, self_draw_win_value=self_cash,
                                         self_draw_chance=self_win, ron_chance=ron,
                                         immediate_risk=scale*root_risk[code],
                                         rival_self_draw_cost=rival_cost, next_ready_chance=next_ready,
                                         expected_future_risk=scale*future_risk)
                if horizon == 3:
                    metrics[scenario]['third_draw_win_value'] = third_value
            candidates_out[code] = dict(**metrics[representative], shanten=shanten,
                scenario_net={s:v['net_value'] for s,v in metrics.items()},
                scenario_details=metrics if wall_range is not None else None,
                first_draw_branches=branches,
                patterns_by_gross_value=dict(patterns.most_common()),
                opponent_sequences={s:sequences[s][code] for s in seats})
        check()
        rival_modeled = wall_range is not None
        limitation = ('对手自摸付款和提前退出使用情景估算。' if rival_modeled
                      else '未计他家先自摸的付款。')
        if horizon == 3:
            limitation += '每次首摸后，用第三轮收益比较两条弃牌路线，按已摸出的牌扣减库存。'
        return dict(complete=True, reason=f'public_{"two" if horizon == 2 else "three"}_draw_comparison',
                    candidates=candidates_out, horizon=horizon, wall_tiles=remaining, active_payers=len(seats), calibrated=False,
                    rival_self_draw_modeled=rival_modeled,
                    room_scoring_available=known_scoring,
                    units='base_stake_model' if known_scoring else 'uncalibrated_base_multiplier',
                    limitations='固定席次，按情景估算对手摸切和点炮成本。'+limitation+'碰杠及流局另计。'
                    if horizon == 3 else '两轮固定席次，按情景估算对手摸切和点炮成本。'+limitation+'碰杠及流局另计。')
    except BudgetExpired:
        return fail('timeout')

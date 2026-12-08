"""Exact <=2-own-draw single-player model; NOT actual win rate or payout EV.

Uniform public unseen copies include opponents' hands. No opponent events,
pung/kong, wall-order inference or future discard safety are modeled. The
continuation maximizes self-draw chance, then fan value; it cannot see draw two.
All supplied candidates finish together or the whole result is discarded.
"""
from collections import Counter
from time import monotonic

import mj_engine as E
import decision_value as V
from tile_state import tile_code


class _Expired(Exception):
    pass


def evaluate_discards(hand, meld_k, state, visible, candidates, draws=2, deadline=None):
    """Return complete metrics keyed by tile, or None if the budget expires.

Input visible counts include the full current hand, hence the initial discard
remains known. Subsequent discards never return to the unseen pool. The count
validation also prevents using a fifth copy or inconsistent declared melds.
"""
    def check():
        if deadline is not None and monotonic() >= deadline:
            raise _Expired

    try:
        check()
        if type(draws) is not int or not 0 <= draws <= 2:
            raise ValueError('two-draw model needs a window of 0, 1 or 2')
        if (len(hand) + 3 * meld_k != 14 or any(type(c) is not int or not 0 <= c < 27 for c in hand)
                or len(state.get('melds') or []) != meld_k):
            raise ValueError('incomplete hand or meld context')
        groups = []
        for m in state.get('melds') or []:
            codes = [tile_code(t) for t in m.get('tiles') or []]
            if (len(codes) not in (3, 4) or None in codes or len(set(codes)) != 1):
                raise ValueError('unknown Sichuan pung/kong')
            groups.append(tuple(codes))
        groups = tuple(groups)
        own = Counter(hand)
        for g in groups:
            own.update(g)
        if any(n > 4 for n in own.values()):
            raise ValueError('more than four copies')
        known = {c: max(own[c], visible.get(c, 0)) for c in range(27)}
        if any(type(n) is not int or not 0 <= n <= 4 for n in known.values()):
            raise ValueError('invalid visible inventory')
        unseen = {c: 4 - known[c] for c in range(27)}
        pool = sum(unseen.values())
        forced = {c for c in hand if c // 9 == state.get('dingque_suit')}
        legal = forced or set(hand)
        choices = sorted(set(candidates))
        if not choices or not set(choices) <= legal:
            raise ValueError('illegal initial discard')
        horizon = min(draws, pool)
        # Local cache is valid for this unchanged meld/dingque context. Counts
        # for each drawn copy are applied separately, outside the wait cache.
        waits_cache = {}

        def winning_shapes(rest):
            key = tuple(sorted(rest))
            if key not in waits_cache:
                check()
                waits_cache[key] = V.live_waits(list(key), meld_k, state, known)
                check()
            return waits_cache[key]

        results = {}
        for choice in choices:
            check()
            rest = list(hand); rest.remove(choice)
            initial_xt = E.xiangting(rest, meld_k)
            check()
            chance = fan_value = ready_chance = 0.0
            continuations = []
            if horizon:
                direct = winning_shapes(rest) if initial_xt == 0 else {}
                for draw, count in unseen.items():
                    check()
                    if not count:
                        continue
                    weight = count / pool
                    if draw in direct:
                        chance += weight
                        fan_value += weight * direct[draw]['fan']
                        continuations.append({'draw': draw, 'copies': count, 'action': 'hu',
                                              'chance': 1.0})
                        continue
                    if horizon < 2:
                        continue
                    drawn = rest + [draw]
                    # Without a ready-making first draw a one-away hand cannot
                    # win on draw two; its weight is still in the denominator.
                    if E.xiangting(drawn, meld_k) > 0:
                        continue
                    check()
                    next_forced = {c for c in drawn if c // 9 == state.get('dingque_suit')}
                    best_key = (0.0, 0.0, -28)
                    best_discard = None
                    for discard in sorted(next_forced or set(drawn)):
                        check()
                        after = list(drawn); after.remove(discard)
                        if E.xiangting(after, meld_k) != 0:
                            continue
                        waits = winning_shapes(after)
                        live = [(max(0, item['count'] - (c == draw)), item['fan'])
                                for c, item in waits.items()]
                        p = sum(n for n, _ in live) / (pool - 1)
                        f = sum(n * fan for n, fan in live) / (pool - 1)
                        key = (p, f, -discard)
                        if key > best_key:
                            best_key, best_discard = key, discard
                    p, f, _ = best_key
                    chance += weight * p
                    fan_value += weight * f
                    if p > 0:
                        ready_chance += weight
                        continuations.append({'draw': draw, 'copies': count, 'discard': best_discard,
                                              'chance': p})
            check()
            results[choice] = {'self_draw_chance': chance, 'fan_value': fan_value,
                               'first_draw_live_ready_chance': ready_chance,
                               'shanten': initial_xt, 'continuations': continuations}
        check()
        return {'complete': True, 'draws': horizon, 'unseen_pool': pool, 'candidates': results,
                'basis': '未见牌均匀无放回抽样；第一摸后重新选合法弃牌；不含碰杠、对手放炮或未来出牌风险；非实际胡率'}
    except _Expired:
        return None


def dominating_choice(baseline, metrics, outs, risks, pressures):
    """Conservative Pareto improvement; no invented exchange rate risk <-> fan.

Improve modeled chance strictly, without losing modeled fan or immediate
improvement copies or increasing current individual/aggregate risk. Preserved
special-route restrictions are enforced by the caller.
"""
    base = metrics[baseline]
    eligible = [c for c, m in metrics.items()
                if m['self_draw_chance'] > base['self_draw_chance'] + 1e-12
                and m['fan_value'] + 1e-12 >= base['fan_value']
                and outs[c] >= outs[baseline]
                and risks[c] <= risks[baseline]
                and pressures[c] <= pressures[baseline]]
    return max(eligible, key=lambda c: (metrics[c]['self_draw_chance'], metrics[c]['fan_value'],
                                       -pressures[c], -risks[c], -c), default=baseline)

"""Compare legal mid/late discards over public two-draw scenarios."""
from math import isfinite
from time import monotonic

from live_advice.evening_room_scoring import RULES_SHA256
from live_advice.public_wall import retired_wall_bounds, snapshot_wall
from srv.tile_state import tile_code


VERSION = 'late-discard-public-horizon-v2'
MIN_NET_EDGE = .20
MIN_RISK_REDUCTION = .15
MAX_READY_LOSS = .08


def auto_choice(rows, baseline, distances):
    base = rows[baseline].get('scenario_details') or {}
    if distances[baseline] != 1 or len(base) != 3:
        return baseline
    edges = {baseline: 0.}
    for tile, row in rows.items():
        scenarios = row.get('scenario_details') or {}
        if tile == baseline or distances[tile] != 1 or set(scenarios) != set(base):
            continue
        net, loss, immediate, ready = 'net_value', 'risk_cost', 'immediate_risk', 'next_ready_chance'
        pairs = [(base[key], scenarios[key]) for key in base]
        if not all(isfinite(metrics.get(field, float('nan'))) for pair in pairs
                   for metrics in pair for field in (net, loss, immediate, ready)):
            continue
        edge = min(b[net] - a[net] for a, b in pairs)
        if edge >= MIN_NET_EDGE and all(
                a[loss] - b[loss] >= MIN_RISK_REDUCTION and b[immediate] <= a[immediate]
                and a[ready] - b[ready] <= MAX_READY_LOSS for a, b in pairs):
            edges[tile] = edge
    return max(edges, key=lambda tile: (edges[tile], -tile))


def review(body, response, core, compare, *, automatic=True):
    if response.get('action_type') != 'discard' or body.get('available') != ['discard']:
        return response
    plan, settings = body.get('manual_plan') or {}, body.get('big_hand') or {}
    if (not isinstance(plan, dict) or plan.get('mode', 'auto') != 'auto'
            or not isinstance(settings, dict) or settings.get('level') not in (1, 2)
            or body.get('use_rl') or body.get('cooperative')):
        return response
    try:
        state = core.RR.bind(body)['state']
        if (core.RR.fingerprint(state.get('room_options') or {}) != RULES_SHA256
                or core.RR.clear_multiplier(state) != 16
                or state.get('pending_tile') is not None or state.get('stage') not in (None, 'discard')):
            return response
        won = state['won_players']
        if won:
            wall = retired_wall_bounds(dict(body, state=state), include_consistent=True)
            if not wall:
                return response
            lower, upper = wall['lower'], wall['upper']
        else:
            wall = snapshot_wall(state)
            if not wall:
                return response
            lower = upper = wall['tiles']
        if upper > 32 or lower < 2 * (4 - len(won)):
            return response
        hand = [tile_code(t) for t in state['hand']]
        lack = state.get('dingque_suit')
        if None in hand or type(lack) is not int or any(c // 9 == lack for c in hand):
            return response
        meld_k = len(state['melds'])
        baseline = core.MS._label_code(response.get('tile_label'))
        distances = {}
        for tile in sorted(set(hand)):
            rest = hand.copy()
            rest.remove(tile)
            distances[tile] = core.E.xiangting(rest, meld_k)
        if distances.get(baseline) not in ((0, 1) if won else (1,)):
            return response
        choices = [tile for tile, d in distances.items() if 0 <= d <= distances[baseline]]
        if len(choices) < 2:
            return response
        result = compare(state, hand, meld_k, choices, monotonic() + .30, wall_range=(lower, upper))
        rows = result.get('candidates') or {}
        if (not result.get('complete') or not result.get('room_scoring_available')
                or set(rows) != set(choices)):
            return response
        payers = result['active_payers']
        length = f'{lower}张' if lower == upper else f'{lower}至{upper}张'
        selected = (auto_choice(rows, baseline, distances) if automatic and not won
                    and body.get('auto_play') is not False else baseline)
        kind = '换听' if distances[baseline] == 0 else '做牌'
        line = f'中后段{kind}试算，余墙{length}，此刻自摸最多{payers}家付款。'
        chosen = rows[selected]
        if selected != baseline:
            first = core.A.human(core.label_of(baseline))
            second = core.A.human(core.label_of(selected))
            line = f'中后段由打{first}改打{second}，同为一向听，各情景的预计净值更高、点炮成本更低。' + line
        if distances[baseline] == 1:
            line += f'按当前建议，下一摸转活听的情景估计约{chosen["next_ready_chance"]:.0%}。'
        line += (f'两摸收入估算：接炮{chosen["ron_win_value"]:.2f}，自摸{chosen["self_draw_win_value"]:.2f}。'
                 f'估算支出：点炮{chosen["risk_cost"]:.2f}，付他家自摸{chosen["rival_self_draw_cost"]:.2f}。')
        comparison = dict(mode='guarded_auto' if selected != baseline else 'advice_only',
                          baseline=core.label_of(baseline), selected=core.label_of(selected),
                          changed=selected != baseline,
                          lower=lower, upper=upper, current_payers=payers,
                          phase=kind, calibrated=False, horizon_own_draws=2,
                          scenarios=len(rows[baseline]['scenario_net']),
                          candidates={core.label_of(t): {k: rows[t][k] for k in (
                              'shanten', 'win_value', 'ron_win_value', 'self_draw_win_value',
                              'risk_cost', 'rival_self_draw_cost',
                              'net_value', 'next_ready_chance', 'scenario_net')} for t in choices},
                          display_text=line)
        if selected != baseline:
            original = response.get('analysis') or {}
            response = core._discard_resp(selected, hand, meld_k, state=state)
            analysis = response['analysis']
            for key in ('manual_plan', 'rl', 'own_turn_cash_status', 'win_cash_status', 'opponents'):
                if key in original:
                    analysis[key] = original[key]
            analysis['note'] = response['reason'] = line
            analysis['wait_inventory'] = core.WI.describe(body, response)
            analysis['chance_analysis'] = core.CH.describe_chances(body, response)
            analysis['explanation'] = core.A.describe(body, response)
        return annotate(response, comparison)
    except (ArithmeticError, AttributeError, KeyError, IndexError, TypeError, ValueError):
        return response


def annotate(response, comparison):
    if not comparison or response.get('tile_label') != comparison['selected']:
        return response
    analysis = dict(response.get('analysis') or {}, late_discard_comparison=comparison)
    line = comparison['display_text']
    text = analysis.get('explanation') or ''
    if not text.startswith(line):
        analysis['explanation'] = (line + '\n' + text.replace(line + '\n', '', 1))[:480]
    return dict(response, analysis=analysis)

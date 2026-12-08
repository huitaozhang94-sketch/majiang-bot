"""Use the frozen profit-route ranking on matching automatic discard decisions."""

from live_advice import evening_room_scoring
from srv.tile_state import tile_code
from training import profit_route_experiment


PROFILE = 'ambitious'
CONTROL_FLAGS = {
    'manual_hu': True, 'disable_risk_penalty': True, 'use_rl': False,
    'use_mabao': False, 'cooperative': False, 'coop_huanpai': False,
}


def _cash_kept_incumbent(response, C):
    cash = (response.get('analysis') or {}).get('own_turn_cash_status') or {}
    if cash.get('status') != 'active':
        return True
    selected, legal = cash.get('selected_action'), cash.get('legal_actions')
    return (cash.get('phase') == 'own_turn' and isinstance(selected, dict)
            and selected.get('type') == 'discard' and type(selected.get('tile')) is int
            and selected == cash.get('baseline_action')
            and C.label_of(selected['tile']) == response.get('tile_label')
            and isinstance(legal, list) and selected in legal
            and all(isinstance(a, dict) and a.get('type') == 'discard' for a in legal))


def _matches(body, response):
    plan, big = body.get('manual_plan'), body.get('big_hand')
    analysis = response.get('analysis')
    return (body.get('ruleset') == 'sichuan' and body.get('available') == ['discard']
            and response.get('action_type') == 'discard'
            and isinstance(analysis, dict) and type(analysis.get('shanten')) is int
            and analysis['shanten'] > 0
            and isinstance(plan, dict) and plan.get('mode') == 'auto' and plan.get('suit') is None
            and body.get('auto_play', True) is True
            and isinstance(big, dict) and big == {'level':1, 'step_penalty':.6, 'min_draws':6}
            and type(big['level']) is int and type(big['min_draws']) is int
            and body.get('overrides') == {}
            and all(body.get(key) is expected for key, expected in CONTROL_FLAGS.items()))


def _valid_board(state, bound_rules):
    from public_feasibility import inventory_evidence

    me, won = state.get('my_index'), state.get('won_players')
    seats, lacks = state.get('present_seats'), state.get('dingque_suits')
    lack, remaining = state.get('dingque_suit'), state.get('remaining_tiles')
    if (type(me) is not int or me not in range(4) or state.get('is_my_turn') is not True
            or state.get('game_over') is not False or state.get('current_player', me) != me
            or state.get('stage', 'discard') != 'discard'
            or type(remaining) is not int or not 5 < remaining <= 55
            or type(lack) is not int or lack not in range(3)
            or not isinstance(seats, list) or any(type(s) is not int for s in seats)
            or sorted(seats) != list(range(4))
            or not isinstance(won, list) or any(type(s) is not int or s not in range(4) for s in won)
            or me in won or len(won) != len(set(won)) or len(won) >= 3
            or not isinstance(lacks, dict) or {str(k) for k in lacks} != {'0','1','2','3'}
            or len(lacks) != 4 or any(type(s) is not int or s not in range(3) for s in lacks.values())
            or lacks.get(str(me), lacks.get(me)) != lack
            or any(state.get(k) for k in ('pending_tile','current_tile','pending_kind','win_offer'))
            or any(state.get(k) not in (None, [], ['discard']) for k in ('pending_actions','pending','actions'))
            or not isinstance(state.get('melds'), list) or not isinstance(state.get('opponent_melds'), dict)
            or not isinstance(state.get('hand'), list) or len(state['hand']) + 3 * len(state['melds']) != 14
            or state.get(bound_rules.KEY) != evening_room_scoring.PROFILE
            or bound_rules.fingerprint(state.get('room_options')) != evening_room_scoring.RULES_SHA256):
        return False
    history = state.get('discards')
    if not isinstance(history, dict) or len(history) != len({str(k) for k in history}):
        return False
    for key, tiles in history.items():
        if str(key) not in ('0','1','2','3') or not isinstance(tiles, list) or any(tile_code(t) is None for t in tiles):
            return False
    return inventory_evidence(state)['verified']


def review(body, response, C):
    """Return the incumbent intact outside the experiment's controls or on an incomplete frame."""
    try:
        if not _matches(body, response) or not _cash_kept_incumbent(response, C):
            return response
        bound = C.RR.bind(body)
        state = bound.get('state')
        if not isinstance(state, dict) or not _valid_board(state, C.RR):
            return response
        # The frozen function enumerates every legal discard. If any leaves a
        # ready hand, it declines the entire decision, including a proposed retreat.
        label, comparison = profit_route_experiment.choose(bound, response, PROFILE)
        if not comparison.get('changed'):
            return response
        best, base = comparison['best'], comparison['baseline']
        hand = C.hand_from_state(state)
        code = next((c for c in hand if C.label_of(c) == label), None)
        if code is None or best['tile'] != label or base['tile'] != response['tile_label']:
            return response
        result = C._discard_resp(code, hand, len(state['melds']), state=state)
        analysis = result['analysis']
        if analysis['shanten'] != best['shanten'] or analysis['shanten'] <= 0:
            return response
        old = response['analysis']
        for key in ('rl','manual_plan','opponents','own_turn_cash_status','win_cash_status','wall_inventory'):
            if key in old:
                analysis[key] = old[key]
        analysis['route_cn'] = best['route']
        analysis['profit_route'] = dict(comparison, profile=PROFILE, selected=label,
                                         scores_are_relative=True)
        cash = analysis.get('own_turn_cash_status') or {}
        if cash.get('status') == 'active':
            analysis['own_turn_cash_status'] = dict(cash, status='incumbent_reviewed',
                message='终局模型保留原建议；未听牌路线比较后改打' + C.A.human(label) + '。')
        analysis['wait_inventory'] = C.WI.describe(bound, result)
        # CH takes the alternate label from decision_candidates. Pass only the
        # paired incumbent, without republishing its superseded recommendation.
        chance_input = dict(result, analysis=dict(analysis, decision_candidates=[{'tile':base['tile']}]))
        analysis['chance_analysis'] = C.CH.describe_chances(bound, chance_input)
        def describe(row):
            return '打%s走%s，%d向听，牌型潜力%.2f、点炮风险指标%.2f' % (
                C.A.human(row['tile']), row['route'], row['shanten'], row['material'], row['risk'])
        reason = '建议%s。备选%s。综合牌河、副露和对手定缺，两项为相对评分。' % (
            describe(best), describe(base))
        result['reason'] = analysis['note'] = reason
        lines = [reason, *C.A.sequence_lines(analysis, label), *C.A.chance_lines(analysis['chance_analysis'])]
        analysis['explanation'] = '\n'.join(lines)[:480]
        return result
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return response


def compare_for_panel(body, response, C):
    """Show the experimental discard while preserving every field describing the actual move."""
    candidate = review(body, response, C)
    if candidate is response:
        return response
    comparison = candidate['analysis']['profit_route']
    base, best = comparison['baseline'], comparison['best']
    selected, alternative = response['tile_label'], candidate['tile_label']
    text = ('当前建议打%s。人工备选打%s走%s，%d向听。点炮风险指标从%.2f变为%.2f。'
            % (C.A.human(selected), C.A.human(alternative), best['route'],
               best['shanten'], base['risk'], best['risk']))
    info = dict(comparison, mode='advice_only', applied=False, changed=False,
                selected=selected, alternative=alternative)
    analysis = dict(response['analysis'], profit_route=info)
    analysis['explanation'] = (text + '\n' + (analysis.get('explanation') or '')).rstrip()[:480]
    return dict(response, analysis=analysis)

"""Attach source and sequence evidence to the same wait list the native panel uses."""

from live_advice import complete_flush_candidates as flush
from live_advice import exchange_stock, meld_review, ready_review, wait_availability, stock_evidence
from math import isfinite


def _future_board(state, inventory, C):
    """Account for a newly offered winning tile still absent from the unclaimed river."""
    from public_feasibility import inventory_evidence
    evidence = inventory_evidence(state)
    if not evidence['verified']:
        return None
    differences = {}
    for row in inventory.get('waits') or []:
        code = flush.BASE._label_code(row.get('tile'))
        if code is None:
            return None
        delta = row['seen'] - evidence['counts'].get(code, 0)
        if delta:
            differences[code] = delta
    if not differences:
        return state
    current = inventory.get('current_win') or {}
    offered = flush.BASE._label_code(current.get('tile'))
    if (offered is None or not current.get('available_now') or state.get('is_my_turn') is not False
            or differences != {offered: 1}):
        return None
    return dict(state, river=[*state['river'], C.V.tile(offered)])


def _wait_review(body, response, C, swap=None):
    analysis = response.get('analysis') or {}
    inventory = analysis.get('wait_inventory') or {}
    body = C.RR.bind(body)
    prefix = ''
    if response.get('action_type') == 'peng':
        comparison = analysis.get('meld_review') or {}
        discard = comparison.get('example_discard')
        if not discard:
            if not inventory.get('waits') and not comparison:
                return response
            message = ('碰后所有合法弃牌均不能立即活听。' if comparison else
                       '碰后听口将在选定弃牌后重算。')
            return dict(response, analysis=dict(analysis, wait_inventory=dict(
                status='after_peng_pending_discard', reference='after_peng', waits=[],
                total_unseen=None, display_text=message)))
        state = body['state']
        offer = flush.BASE._label_code(response.get('tile_label'))
        _, post = C.V.pung_state(C.hand_from_state(state), offer, state)
        for key in (state.get('my_index'), str(state.get('my_index'))):
            mirrors = post.get('opponent_melds') or {}
            if key in mirrors and mirrors[key] == state.get('melds'):
                mirrors[key] = post['melds']
        post.update(is_my_turn=True, pending_actions=[], pending=[], actions=[], pending_tile=None, last_tile=None)
        body = dict(body, state=post, available=['discard'])
        inventory = dict(C.WI.describe(body, dict(action_type='discard', tile_label=discard)),
                         reference='if_peng_then_discard')
        prefix = '碰后若打%s，' % C.A.human(discard)
        if not inventory.get('waits'):
            return dict(response, analysis=dict(analysis, wait_inventory=dict(
                inventory, display_text=prefix + '还没有可以立即胡的听口。')))
    if not inventory.get('waits'):
        return response
    state = _future_board(body['state'], inventory, C)
    if state is None:
        return response
    codes = {flush.BASE._label_code(row['tile']) for row in inventory['waits']}
    ready_discard = (response.get('action_type') == 'discard' and body.get('available') == ['discard']
                     and analysis.get('shanten') == 0 and not (analysis.get('river_horizon') or {}).get('complete'))
    if ready_discard:
        shape, hand = flush.BASE._state(body, C)
        if shape is not None:
            for waits in C.E.waits_by_discard(hand, len(shape.get('melds') or [])).values():
                codes.update(c for c in waits if 0 <= c < 27)
    assessment = wait_availability.describe(state, sorted(codes))
    if not assessment.get('inventory_verified'):
        return response
    rows = assessment['tiles']
    if ready_discard:
        from public_feasibility import inventory_evidence
        counts = inventory_evidence(state)['counts']
        sources = {code:(r['self_draw'], r['release']) for code, r in rows.items()
                   if r['unseen'] == 4 - counts.get(code, 0)
                   and all(type(r.get(k)) in (float, int) and isfinite(r[k]) and r[k] >= 0
                           for k in ('self_draw', 'release'))}
        response = ready_review.choose(body, response, C, counts, sources if assessment['verified'] else None)
        analysis = response['analysis']
        inventory = analysis['wait_inventory']
    selected = {}
    for row in inventory['waits']:
        code = flush.BASE._label_code(row['tile'])
        if code not in rows or rows[code]['unseen'] != row['unseen']:
            return response
        selected[code] = rows[code]
    available_now = (inventory.get('current_win') or {}).get('available_now')
    if available_now:
        prefix = '当前这张可以胡。'
    if inventory.get('reference') == 'discard_current_draw_reference':
        prefix += '以下按打回刚摸的牌估计。'
    elif available_now:
        prefix += '以下估计点过后的牌源。'
    bounds = exchange_stock.limits(state, swap) if inventory.get('reference') != 'if_peng_then_discard' else {}
    location = stock_evidence.estimate(state, selected, bounds)
    notes = []
    exchange_lines = []
    for code,row in selected.items():
        bound = bounds.get(code)
        if bound and bound['unseen'] != row['unseen']:
            bound = None
        if bound:
            tile = C.A.human(C.label_of(code))
            detail = (f"换出过{bound['sent']}张{tile}，余下{bound['unseen']}张未见中至少"
                      f"{bound['outside_wall_min']}张在他家，牌墙最多{bound['wall_max']}张。")
            if bound['wall_max'] == 0:
                detail += '这张以后无法自摸。'
            if bound['retired_min']:
                detail += f"已胡者至少占{bound['retired_min']}张，后续可取得至多{bound['future_access_max']}张。"
            exchange_lines.append(detail)
            row = dict(row, exchange_bound=bound, public_text=row['public_text']+'。'+detail.rstrip('。'))
            selected[code] = row
        if location and row['unseen']:
            entry = location['tiles'][code]
            hands = entry['concealed_by_seat']
            note = (f"{row['public_text']}。模型估计墙内约{entry['wall']:.1f}张，"
                    f"其他家暗手约{sum(hands.values()):.1f}张")
            if location['retired']:
                frozen = sum(hands[s] for s in location['retired'])
                note += f"（其中已胡者约{frozen:.1f}张）"
            selected[code] = dict(row, text=note+'。', stock_location_estimate=entry)
            if bounds:
                selected[code]['wall_expected'] = entry['wall']
                draw = row.get('self_draw')
                if draw is not None:
                    selected[code]['self_draw'] = entry['wall'] / location['wall_tiles'] if draw > 0 else 0.
                selected[code].update(release=None, release_by_seat={})
            notes.append(selected[code]['text'])
        elif bound:
            selected[code] = dict(row, text=row['public_text']+'。', wall_expected=None,
                                  self_draw=0. if bound['wall_max']==0 else None, release=None, release_by_seat={})
            notes.append(selected[code]['text'])
        elif row.get('text'):
            notes.append(row['text'])
    if not notes:
        return response
    if not location and not assessment['verified'] and inventory['total_unseen']:
        notes.append('已胡玩家的暗牌也会占张，墙内余量未知。' if state.get('won_players') else
                     '牌墙与各家暗手张数尚未核对，墙内余量未知。')
    updated = dict(inventory, availability=dict(assessment, tiles=selected, text='\n'.join(notes)),
                   display_text=prefix + '听口共%d张公开未见。\n' % inventory['total_unseen'] + '\n'.join(notes))
    if location:
        updated['stock_estimate'] = location
    result = dict(analysis, wait_inventory=updated)
    if exchange_lines:
        result['exchange_wait_bounds'] = {c: row['exchange_bound'] for c, row in selected.items() if 'exchange_bound' in row}
        result['explanation'] = '\n'.join(exchange_lines + [str(analysis.get('explanation') or '')])
    return dict(response, analysis=result)


def review(body, response, C, swap=None):
    result = response
    try:
        state = body.get('state') or {}
        menu = body.get('available')
        if (state.get('is_my_turn') is False and not state.get('pending_actions')
                and isinstance(menu, list) and any(a in ('peng','gang','hu','tang') for a in menu)):
            body = dict(body, state=dict(state, pending_actions=menu))
        result = meld_review.review(body, result, C)
        return _wait_review(body, result, C, swap)
    except (IndexError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        # An incomplete wire snapshot must still deliver the already legal action.
        return dict(result, analysis=dict(result.get('analysis') or {},
                    public_board_review_status='unavailable_' + type(exc).__name__))

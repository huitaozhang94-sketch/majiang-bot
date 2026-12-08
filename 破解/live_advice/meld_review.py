"""Compare fixed ready waits on a native opponent discard offering peng and guo."""
from math import isfinite

from live_advice import legal_progress, wait_availability


def _wait_row(waits, sources, limit, C):
    row = dict(waits={}, unseen=0, draw_access=0., release_access=0.,
               neutral_value=0., draw_value=0., release_value=0.)
    cap = limit['multiplier_cap'] if limit else float('inf')
    zimo = 2 if limit and limit['zimo_mode'] == 'add_fan' else 1
    for code, value in waits.items():
        source = sources.get(code) or {}
        draw, release = source.get('self_draw'), source.get('release')
        if (source.get('unseen') != value['count']
                or any(type(v) not in (int, float) or not isfinite(v) or v < 0
                       for v in (draw, release))):
            return None
        fan = value['fan']
        row['waits'][C.label_of(code)] = dict(unseen=value['count'], fan=fan, pattern=value['name'],
                                              self_draw=draw, release=release)
        row['unseen'] += value['count']
        row['draw_access'] += draw
        row['release_access'] += release
        row['neutral_value'] += value['count'] * min(cap, fan)
        row['draw_value'] += draw * min(cap, fan * zimo)
        row['release_value'] += release * min(cap, fan)
    return row


def _pass_dominates(passing, call):
    keys = ('draw_access', 'release_access', 'neutral_value', 'draw_value', 'release_value')
    return (all(passing[k] >= call[k] - 1e-9 for k in keys)
            and any(passing[k] > call[k] + 1e-9 for k in ('draw_value', 'release_value')))


def _structural(body, response, C, hand, after, options, before, pressure):
    state = body['state']
    lack, mk = state['dingque_suit'], len(state['melds'])
    kept = [c for c in hand if c // 9 != lack]
    forced = {c for c in after if c // 9 == lack}
    original = C.E.xiangting(kept, mk)
    comparison = {}
    for discard in sorted(forced or set(after)):
        rest = after.copy()
        rest.remove(discard)
        kept_after = [c for c in rest if c // 9 != lack]
        name = C.label_of(discard)
        comparison[name] = dict(shanten=C.E.xiangting(kept_after, mk + 1),
                                lack_count=len(rest) - len(kept_after),
                                waits=[C.label_of(c) for c in options.get(discard, {})],
                                discard_pressure=pressure.get(discard))
    if not comparison:
        return response
    analysis = response.get('analysis') or {}
    example = (analysis.get('call_comparison') or {}).get('planned_discard')
    if example not in comparison:
        example = min(comparison, key=lambda c: (comparison[c]['shanten'], not comparison[c]['waits'],
                      comparison[c]['discard_pressure'] if comparison[c]['discard_pressure'] is not None else float('inf')))
    row = comparison[example]
    closed = all(C.MS.MT._closed_group(m, state['my_index']) for m in state['melds'])
    closed_cost = closed and (state.get('room_options') or {}).get('byMenQingZhongZhang') == 1
    costs = (['门清加番资格'] if closed_cost else []) + (['七对资格'] if not mk else [])
    stage = '清缺后的结构向听' if len(kept) != len(hand) else '向听'
    summary = (f"过牌保留当前牌形。碰后例如打{C.A.human(example)}，"
               f"{stage}由{original}变为{row['shanten']}。")
    if forced:
        summary += f"缺门牌由{len(hand) - len(kept)}张降至{row['lack_count']}张。"
    if costs:
        summary += '碰后失去' + '、'.join(costs) + '。'
    if row['waits']:
        summary += '该弃牌可听' + '、'.join(C.A.human(w) for w in row['waits']) + '。'
    else:
        summary += '这一步还不能活听。'
    if row['discard_pressure'] is not None:
        summary += f"这张牌的即时点炮压力指标{row['discard_pressure']:.2f}。"
    metrics = dict(scope='structural', baseline=response['action_type'], selected=response['action_type'],
                   changed=False, passing=dict(shanten=original, lack_count=len(hand) - len(kept),
                   waits=[C.label_of(c) for c in before]), after_peng=comparison,
                   example_discard=example, lost_eligibility=costs,
                   basis='仅比较牌形和当前弃牌风险，未估算整局收益。')
    return dict(response, analysis=dict(analysis, meld_review=metrics,
                explanation=(summary + '\n' + analysis.get('explanation', ''))[:480]))


def _explain_lack(result, state, C, hand, after, visible, options, pressure):
    lack = state['dingque_suit']
    forced = sorted({c for c in after if c // 9 == lack})
    if not forced:
        return result
    unseen = tuple(4-visible.get(c,0) for c in range(27))
    groups = len(state['melds'])
    def measure(cards, count):
        held = tuple(cards.count(c) for c in range(27))
        value = legal_progress.completion(held, unseen, lack, count)
        if value is None:
            return dict(minimum_acquisitions=None, shanten=None, improving_unseen=0)
        return dict(minimum_acquisitions=value[0], shanten=value[0]-1,
                    improving_unseen=sum(value[1].values()))

    passing = measure(hand, groups)
    # Every legal mandatory discard is in the lack suit. Each leaves the same
    # legal completion targets and inventory; actual immediate risks can differ.
    rest = after.copy()
    rest.remove(forced[0])
    calling = measure(rest, groups+1)
    analysis = dict(result.get('analysis') or {})
    review = dict(analysis['meld_review'])
    previous = dict(analysis.get('call_comparison') or {})
    labels = {C.label_of(c):c for c in forced}
    example = previous.get('planned_discard') or review.get('example_discard')
    if example not in labels:
        example = C.label_of(min(forced,key=lambda c:pressure.get(c,float('inf'))))
    discard = labels[example]
    prior_lack = sum(c//9==lack for c in hand)
    review['passing'] = dict(review.get('passing') or {},**passing)
    review['after_peng'] = {k:dict(v,**calling) for k,v in review['after_peng'].items()}
    review.update(example_discard=example,progress_basis='legal_completion_with_public_stock')
    previous.update(planned_discard=example,discard_is_example=True,lack_before=prior_lack,
                    lack_after_discard=prior_lack-1,projected_shanten_before=passing['shanten'],
                    projected_shanten_after=calling['shanten'],projected_outs_before=passing['improving_unseen'],
                    projected_outs_after=calling['improving_unseen'],basis='按定缺、现有副露及公开未见牌计算合法成牌距离')
    def distance(row):
        if row['minimum_acquisitions'] is None:
            return '按公开库存已无法补齐合法胡牌'
        return f"还需进{row['minimum_acquisitions']}张（{row['shanten']}向听），有{row['improving_unseen']}张公开未见改善牌"
    summary = (f"过牌{distance(passing)}。碰后例如打{C.A.human(example)}，缺门牌从{prior_lack}张减至{prior_lack-1}张，"
               f"{distance(calling)}。")
    need = passing['minimum_acquisitions']
    if (need is not None and need == calling['minimum_acquisitions']
            and passing['improving_unseen'] < calling['improving_unseen']):
        summary = (
            f"碰后例如打{C.A.human(example)}，缺门牌从{prior_lack}张减至{prior_lack-1}张。"
            f"碰和过都还需进{need}张（{need-1}向听）。碰后公开未见改善牌从"
            f"{passing['improving_unseen']}张增至{calling['improving_unseen']}张，对手仍可能留用。")
    closed = all(C.MS.MT._closed_group(m,state['my_index']) for m in state['melds'])
    costs = (['门清加番'] if closed and (state.get('room_options') or {}).get('byMenQingZhongZhang')==1 else [])
    if not groups:
        costs.append('七对资格')
    if costs:
        summary += '碰后失去'+'、'.join(costs)+'。'
    if discard in pressure:
        summary += f"打{C.A.human(example)}的即时点炮压力指标为{pressure[discard]:.2f}。"
    if options.get(discard):
        summary += '打出后可以听'+'、'.join(C.A.human(C.label_of(c)) for c in options[discard])+'。'
    cost = analysis.get('call_pattern_cost')
    if isinstance(cost,dict):
        analysis['call_pattern_cost'] = dict(cost,shanten_before=passing['shanten'],shanten_after=calling['shanten'])
    analysis.update(meld_review=review,call_comparison=previous,explanation=summary,note=summary)
    return dict(result,reason=summary,analysis=analysis)


def review(body, response, C):
    """Keep an incumbent call unless every immediate ready line loses value to passing."""
    action = response.get('action_type')
    plan = body.get('manual_plan')
    if (action not in ('peng', 'guo', 'pass') or body.get('ruleset') != 'sichuan'
            or body.get('use_rl') or body.get('cooperative')
            or (plan is not None and (not isinstance(plan, dict) or plan.get('mode') != 'auto'))):
        return response
    body = C.RR.bind(body)
    state = body.get('state') or {}
    menu = set(body.get('available') or [])
    for key in ('pending_actions', 'pending', 'actions'):
        if state.get(key):
            menu.update(state[key])
    if (not menu <= {'peng', 'pass', 'guo'} or 'peng' not in menu or not menu & {'pass', 'guo'}
            or state.get('is_my_turn') is not False or state.get('game_over') is not False
            or not isinstance(state.get('won_players'), list) or state.get('my_index') in state['won_players']
            or type(state.get('dingque_suit')) is not int or state['dingque_suit'] not in range(3)):
        return response
    hand = C.hand_from_state(state)
    mk = C.meld_k_from_state(state)
    offer, _ = C._offered_tile(state, menu, hand, mk)
    river = state.get('river')
    if (offer is None or not river or C.tile_to_engine(river[-1]) != offer
            or hand.count(offer) < 2 or len(hand) + 3 * mk != 13
            or offer // 9 == state['dingque_suit']
            or (action == 'peng' and response.get('tile_label') != C.label_of(offer))):
        return response
    public_offer, _ = C._offered_tile(dict(state, pending_tile=None, last_tile=None), menu, hand, mk)
    if public_offer != offer:
        return response
    from public_feasibility import inventory_evidence
    from infer import infer_all

    evidence = inventory_evidence(state)
    if not evidence['verified']:
        return response
    stock = evidence['counts']
    before = C.V.live_waits(hand, mk, state, stock)
    after, post = C.V.pung_state(hand, offer, state)
    me = state['my_index']
    post['is_my_turn'] = True  # the mandatory discard follows the call, without a draw
    for key in (me, str(me)):
        if key in (post.get('opponent_melds') or {}):
            if post['opponent_melds'][key] and post['opponent_melds'][key] != state.get('melds'):
                return response
            post['opponent_melds'][key] = post['melds']
    forced = {c for c in after if c // 9 == state['dingque_suit']}
    options = {}
    for discard in sorted(forced or set(after)):
        rest = after.copy()
        rest.remove(discard)
        waits = C.V.live_waits(rest, mk + 1, post, stock)
        if waits:
            options[discard] = waits
    profiles = infer_all(post, me)
    legal = sorted(forced or set(after))
    risk = C.S.loss_pressure(post, me, legal, profiles)[0] if profiles else {}
    def structural():
        result = _structural(body, response, C, hand, after, options, before, risk)
        return _explain_lack(result, state, C, hand, after, stock, options, risk)
    if not options and not before:
        return structural()
    codes = set(before).union(*(set(w) for w in options.values()))
    # The native client often sends the response menu only at the request level.
    pass_sources = wait_availability.describe(dict(state, pending_actions=sorted(menu)), codes)
    if not pass_sources['verified']:
        return structural()
    call_sources = wait_availability.describe(post, codes)
    if not call_sources['verified']:
        return structural()
    limit = C.V.room_limit(state)
    passing = _wait_row(before, pass_sources['tiles'], limit, C)
    candidates = {}
    for discard, waits in options.items():
        row = _wait_row(waits, call_sources['tiles'], limit, C)
        if row is None or discard not in risk or not isfinite(risk[discard]):
            return structural()
        candidates[C.label_of(discard)] = dict(row, discard_pressure=risk[discard])
    if passing is None:
        return structural()
    changed = bool(action == 'peng' and passing['draw_value'] + passing['release_value'] > 0
                   and limit and limit['zimo_mode'] == 'add_fan'
                   and all(_pass_dominates(passing, row) for row in candidates.values()))
    best = max(candidates, key=lambda t: (candidates[t]['draw_value'] * len(profiles)
                                          + candidates[t]['release_value'],
                                          -candidates[t]['discard_pressure']), default=None)
    def waits_text(row):
        if not row['waits']:
            return '暂无活听'
        cap = limit['multiplier_cap'] if limit else float('inf')
        tiles = '、'.join(f"{C.A.human(label)}({min(cap, value['fan']):g}倍)"
                         for label, value in row['waits'].items())
        return f"听{tiles}，一轮自摸估计{row['draw_access']:.1%}，对手摸切估计{row['release_access']:.2f}张"
    summary = f"过牌：{waits_text(passing)}。"
    if best:
        candidate = candidates[best]
        summary += (f"碰后例如打{C.A.human(best)}：{waits_text(candidate)}，"
                    f"即时点炮压力指标{candidate['discard_pressure']:.2f}。")
    else:
        summary += '碰后所有合法弃牌均无活听。'
    if changed:
        summary += '建议过，保留原听口，免去碰后的即时出牌风险。'
    selected = ('guo' if 'guo' in menu else 'pass') if changed else action
    metrics = dict(scope='fixed_ready', baseline=action, selected=selected, changed=changed, passing=passing,
                   after_peng=candidates, example_discard=best, room_limit=limit,
                   basis='固定听口一轮内的自摸与摸切机会，分别按牌型倍数加权；点炮压力是相对指标。')
    analysis = dict(response.get('analysis') or {}, meld_review=metrics)
    result = dict(response, analysis=analysis)
    if changed:
        result.update(action_type=selected, reason=summary)
        result.pop('tile_label', None)
        analysis.pop('call_pattern_cost', None)
        analysis['wait_inventory'] = C.WI.describe(body, result)
        analysis['explanation'] = summary
    else:
        analysis['explanation'] = (summary + '\n' + analysis.get('explanation', ''))[:480]
    return _explain_lack(result, state, C, hand, after, stock, options, risk)

"""Conditional room prices for physically feasible clear-triplets routes."""


def clear_triplets_price(body, rules):
    """Shared by the panel and offline evaluations; amounts are per payer in base units."""
    if body.get('ruleset') != 'sichuan':
        return None
    state = rules.bind(body).get('state')
    if not isinstance(state, dict):
        return None
    multiplier = rules.clear_multiplier(state)
    options = state.get('room_options') or {}
    if multiplier != 16 or options.get('byFengDing') != 5 or options.get('byZiMoJiaBei') != 2:
        return None
    return dict(base_multiplier=16, ordinary_ron_min=16, self_draw_per_payer=32, cap=32)


def _correct_selected(analysis, plan, amount):
    old = plan.get('target_fan')
    if type(old) is not int or old == amount:
        return
    previous_reason = plan.get('reason') or ''
    suffix = f'，{old}倍'
    new_reason = previous_reason.removesuffix(suffix) + f'，{amount}倍' if previous_reason.endswith(suffix) else previous_reason

    def correct(text):
        text = text.replace(f'[清对] 目标{old}倍', f'[清对] 目标{amount}倍')
        text = text.replace(f'清对 {old}倍', f'清对 {amount}倍')
        return text.replace(previous_reason, new_reason) if previous_reason != new_reason else text

    revised = dict(plan, target_fan=amount, reason=new_reason)
    if isinstance(plan.get('milestones'), list):
        revised['milestones'] = [
            dict(m, do=correct(m['do'])) if isinstance(m,dict) and isinstance(m.get('do'), str) else m
            for m in plan['milestones']]
    analysis.update(plan=revised, target_fan=amount)
    for key in ('big_hand','note','explanation'):
        if isinstance(analysis.get(key),str):
            analysis[key] = correct(analysis[key])


def annotate(body, response, decider):
    original = response.get('analysis') or {}
    material = original.get('route_material') or {}
    if (response.get('action_type') != 'discard' or body.get('available') != ['discard']
            or type(original.get('shanten')) is not int or original['shanten'] <= 0
            or material.get('reference') != '按建议出牌后' or original.get('route_fan_values')):
        return response
    plan = original.get('plan') or {}
    selected = original.get('route_cn') == '清对' and plan.get('route_cn') == '清对'
    target = plan.get('main_suit') if selected else None
    rows = material.get('candidates') or []
    routes = [r for r in rows if r.get('pattern') == '清对' and type(r.get('suit')) is int
              and r['suit'] in range(3) and type(r.get('missing')) is int and r['missing'] > 0]
    if not routes:
        return response
    price = clear_triplets_price(body, decider.RR)
    if price is None:
        return response
    analysis = dict(original)
    updated = [dict(r, conditional_price=price) if r in routes else r for r in rows]
    analysis['route_material'] = dict(material, candidates=updated)
    is_selected = selected and any(r['suit'] == target for r in routes)
    if is_selected:
        _correct_selected(analysis, plan, price['base_multiplier'])
    closest = min((r for r in routes if not is_selected or r['suit']==target),
                  key=lambda r:(r['missing'],r['suit']))
    line = ''
    if is_selected or closest['missing'] <= 3:
        line = (f"清对（{'万筒条'[closest['suit']]}）还需补{closest['missing']}张，若做成，"
                f"普通接炮至少{price['ordinary_ron_min']}倍底分，自摸每家{price['self_draw_per_payer']}倍封顶。")
        analysis['explanation'] = (line+'\n'+(analysis.get('explanation') or '')).strip()[:480]
    analysis['route_fan_values'] = dict(pattern='清对', mode='conditional_only', **price,
                                        closest=closest, selected=is_selected, display_text=line)
    return dict(response, analysis=analysis)

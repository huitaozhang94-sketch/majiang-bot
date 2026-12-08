"""Concise display-only explanations for the native AI suggestion area."""
import re
from tile_state import tile_code

SUITS = ('万', '筒', '条')


def human(text):
    return re.sub(r'Tile\((wan|tong|tiao),(\d)\)',
                  lambda m: m[2] + {'wan': '万', 'tong': '筒', 'tiao': '条'}[m[1]], str(text or ''))


def sequence_lines(analysis, tile):
    match = re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)', str(tile or ''))
    if not match:
        return []
    code = ('wan', 'tong', 'tiao').index(match[1]) * 9 + int(match[2]) - 1
    candidates = []
    profiles = analysis.get('opponents') or {}
    if profiles and all(((p.get('ron_structures') or {}).get(str(code)) or {}).get('can_ron') is False
                        for p in profiles.values()):
        return ['结构校验：按当前公开库存及定缺，所有未胡对手都无法胡这张；状态变化需重算。']
    for seat, profile in profiles.items():
        evidence = (profile.get('sequence_evidence') or {}).get('candidates') or {}
        possible = (evidence.get(str(code)) or {}).get('possible') or []
        if possible:
            candidates.append((profile.get('tenpai') or 0, str(seat), possible[0]))
    if not candidates:
        return []
    _, seat, option = max(candidates, key=lambda item: (item[0], item[1]))
    return ['顺子线索：P%s可能用%s配成%s；仅表示公开库存允许，暗手未知。' %
            (seat, '+'.join(option['companions']), option['sequence'])]


def chance_lines(chances):
    if (chances or {}).get('unavailable'):
        return ['机会：手牌或副露信息不足，暂不显示概率。']
    value = (chances or {}).get('selected') or {}
    if not value:
        return []
    horizon = value.get('draw_horizon')
    if horizon is None:
        return ['机会：余牌未知，无法估计剩余摸牌机会。']
    if horizon == 0:
        return ['机会：余牌不足，没有完整轮转可供本家再摸牌；不计自摸收益。']
    chance = value.get('self_draw_chance')
    if value.get('shanten') == 0 and chance is not None:
        lines = ['机会：假设未见牌均匀、听口不变，未来%d摸自摸约%.1f%%（不含他人放炮）。' %
                 (horizon, 100 * chance)]
        other = (chances or {}).get('alternative') or {}
        if other.get('self_draw_chance') is not None:
            lines.append('机会对比：打%s，同窗口自摸约%.1f%%。' %
                         (human(other.get('label')), 100 * other['self_draw_chance']))
        return lines
    chance = value.get('improvement_chance')
    if chance is not None:
        if value.get('outs_kind') == '进入合法活听的进张未见张':
            return ['机会：一向听；按未见牌均匀估计，下一摸进入合法活听约%.1f%%，不是胡牌率。' % (100 * chance)]
        return ['机会：未听牌；按未见牌均匀估计，下一摸改善牌形约%.1f%%，不是胡牌率。' % (100 * chance)]
    return ['机会：当前信息不足，无法可靠估计。']


def continuation_lines(search):
    if not search or search.get('status') == 'not_applicable':
        return []
    if not search.get('complete'):
        if search.get('status') == 'timeout':
            return ['前瞻：计算未完整完成，整组回退；未用部分结果改选。']
        return []
    metrics = search.get('candidates') or {}
    selected = metrics.get(search.get('selected')) or {}
    chance = selected.get('self_draw_chance')
    if chance is None or search.get('draws', 0) < 2:
        return []
    others = [(label, m) for label, m in metrics.items() if label != search.get('selected')]
    if search.get('changed'):
        other = (search['baseline'], metrics[search['baseline']])
    else:
        other = max(others, key=lambda x: x[1]['self_draw_chance'], default=None)
    line = '两摸前瞻：未见牌均匀、首摸后重选弃牌，自摸约%.1f%%' % (100 * chance)
    if other:
        line += '；打%s约%.1f%%' % (human(other[0]), 100 * other[1]['self_draw_chance'])
    return [line + '。', '前瞻范围：不含对手放炮、碰杠及未来出牌风险，非实际胡率。']


def inventory_lines(analysis):
    value = analysis.get('wait_inventory') or {}
    rows = value.get('waits') or []
    if not rows:
        return []
    line = '听口余张：' + '、'.join('%s未见%d' % (human(row['tile']), row['unseen']) for row in rows)
    line += '；公开未见不等于牌墙，可能被对手留用。'
    result = [line]
    if (value.get('current_win') or {}).get('available_now'):
        result.append('当前这张仍可胡，未包含在上述未见张数内。')
    elif value.get('status') == 'dead':
        result.append('提醒：已无公开未见活口，继续等原听张缺乏库存支持。')
    return result


def describe(body, response):
    action = response.get('action_type')
    analysis = response.get('analysis') or {}
    reason = human(response.get('reason'))
    if action == 'wait':
        return '\n'.join(['等待：' + (reason or '等待当前手牌和操作按钮同步。')]
                         + inventory_lines(analysis))[:480]
    if action in ('hu', 'zimo'):
        value = analysis.get('hu_value') or {}
        if value.get('status') != 'complete':
            return '当前可合法胡牌；副露或来牌信息不足，暂不显示完整收益估值。'
        kind = {'self_draw': '自摸', 'rob_kong': '抢杠'}.get(value['win_kind'], '接炮')
        lines = ['胡牌比较：当前%s，%s，基础%g倍。' %
                 (kind, value['fan_name'], value['base_fan'])]
        limit = value.get('room_limit') or {}
        if limit:
            lines.append('房规：%d番封顶，胡牌项每家最高%d倍；杠分、转移另计。' %
                         (limit['fan_cap'], limit['multiplier_cap']))
            estimate = value.get('known_pattern_per_payer_estimate')
            if estimate is not None:
                lines.append('按已识别牌型估计每家%g倍；特殊加番仍以牌桌为准，不是本局净收益。' % estimate)
                if value.get('estimated_total_income') is not None:
                    lines.append('预计%d家支付、胡牌项合计%g倍；每家分别封顶，未含杠分和底分换算。' %
                                 (value['estimated_payer_count'],value['estimated_total_income']))
            else:
                lines.append('自摸计分方式未确认，暂不估计每家收益；付款人数及杠分另计。')
        else:
            lines.append('收益范围：未合并自摸、封顶、付款人数及杠分，不是本局净收益。')
        route = value.get('flush_route') or {}
        if route.get('status') == 'requires_side_clearance':
            lines.append('追清成本：暗手还要清掉%d张非%s牌；当前胡牌不能直接算成清一色。' %
                         (route['side_tiles'], SUITS[route['suit']]))
        elif route.get('status') == 'blocked_by_mixed_melds':
            lines.append('追清条件：副露包含异门或信息不全，当前不能按可转清一色估值。')
        else:
            lines.append('当前已是单色结构，仍须按实际牌型与房间规则计分。')
        lines.extend(inventory_lines(analysis))
        manual = body.get('manual_plan') or {}
        if (body.get('manual_hu') is True and manual.get('mode') == 'flush'
                and route.get('status') == 'requires_side_clearance'
                and route.get('suit') == manual.get('suit')):
            pursuit = route.get('next_draw_ready') or {}
            # Put the requested target before inventory so the bounded UI text
            # cannot hide the conflict behind detailed current-wait inventory.
            prompt = '人工指定清一色尚未完成，当前胡牌会结束追清；胡／过由你确认。'
            if pursuit.get('draws'):
                prompt += '下一摸清杂色可转清听的进张：%s；合计未见%d张上限，不是成功率。' % (
                    '、'.join(human(r['tile']) for r in pursuit['draws']), pursuit['unseen_improving_upper'])
            prompt += '过胡仍有再胡限制、点炮及流局风险，不能保证收益更高。'
            lines.insert(1, prompt)
        elif body.get('manual_hu') is True:
            lines.append('AI建议收下当前胡牌；最终由你点击胡／过，未选择会等待。过胡后的再胡限制及损失未完整计价。')
        else:
            lines.append('选择：收下当前胡牌收益；过胡后的再胡限制、失胡及损失尚未完整计价，暂不自动过小胡。')
        return '\n'.join(lines)[:480]
    if action == 'huanpai':
        kept = '、'.join(human(t) for t in response.get('exchange_kept', []))
        pair = response.get('exchange_pairs')
        detail = ('\n对子比较：保留%d对，拆散%d对，整对换出%d组；整对换出可能用于清缺。' %
                  (pair['kept_pairs'],pair['split_pairs'],pair['whole_pairs_sent'])) if pair else ''
        return ('换牌理由：' + reason + ('\n该花色保留：' + kept if kept else '')+detail)[:480]
    if action != 'discard':
        cost=analysis.get('call_pattern_cost') or {}
        if action=='peng' and cost.get('status')=='complete':
            lines=['碰牌比较：'+reason]
            comparison=analysis.get('ming_call_comparison') or {}
            if comparison.get('chosen')=='peng' and comparison.get('pung'):
                p=comparison['pung'];g=comparison['kong']
                lines.append('明杠替代：碰后示例弃%s，活听%d张；杠后活听%d张。两边均比较实际成牌番值；杠的补摸及补摸胡额外加倍上界已计入。' %
                             (human(p['planned_discard']),p['live_outs'],g['live_outs']))
            if cost.get('menqing_lost'):lines.append('番值代价：这次明碰会失去门清加番；同样清一色，门清与开门的倍数不同。')
            elif not cost.get('menqing_switch_confirmed'):lines.append('门清加番开关尚未确认，不能保证碰前碰后同番。')
            if cost.get('seven_pairs_eligibility_lost'):lines.append('资格代价：碰后不能再做七对、清七对或清龙七对；目前有%d对。' % cost['pairs_before'])
            for label,key in (('碰前','ready_fan_before'),('碰后最优结构弃牌','ready_fan_after')):
                values=cost.get(key)
                if values:lines.append(label+'合法活听基础倍数：'+'／'.join('%g'%v for v in values)+'。')
            if cost.get('ready_fan_before') is None:lines.append('碰前尚未听牌，未来大牌番值未完成估值；向听改善不等于收益增加。')
            if cost.get('room_limit'):lines.append('房间封顶、自摸和付款人数还会影响实际收益，不能只比牌型名称。')
            return '\n'.join(lines)[:480]
        detail=''
        if analysis.get('ming_call_comparison'):
            detail='\n已比较碰后弃牌、过与明杠后的活听；包含补摸及补摸胡加倍上界，未完整估算杠分和退税，不是净收益保证。'
        return ('选择理由：' + (reason or '依据当前手牌、规则和可执行按钮选择。')+detail)[:480]

    state = body.get('state') or {}
    plan = analysis.get('plan') or {}
    tile = response.get('tile_label')
    shanten = analysis.get('shanten')
    progress = '已听牌' if shanten == 0 else '%s向听' % shanten
    route = plan.get('route_cn') or analysis.get('route_cn') or '按当前牌形推进'
    lines = ['打法：%s；出%s后%s。' % (route, human(tile), progress)]
    lines.extend(inventory_lines(analysis))
    lines.extend(sequence_lines(analysis, tile))
    lines.extend(chance_lines(analysis.get('chance_analysis')))
    lines.extend(continuation_lines(analysis.get('continuation_search')))
    candidates = analysis.get('decision_candidates') or []
    selected = next((c for c in candidates if c.get('tile') == tile), {})
    other = next((c for c in candidates if c.get('tile') != tile), None)
    if analysis.get('value_chase'):
        alternatives = [c for c in candidates if c.get('tile') != tile]
        other = max(alternatives, key=lambda c: c.get('window_attack', 0), default=None)
    lack = state.get('dingque_suit')
    forced = any((c := tile_code(t)) is not None and c // 9 == lack for t in state.get('hand') or [])
    if forced:
        lines.append('理由：定缺%s尚未清完，规则要求先打缺门牌。' % SUITS[lack])
        forced_options = analysis.get('forced_discard_candidates') or []
        if forced_options:
            lines.append('缺门内比较：' + '、'.join('%s(%.3f)' %
                         (human(c['tile']), c['loss_pressure']) for c in forced_options)
                         + '；数值为相对损失压力，非点炮概率。')
            lines.append('选择：' + ('对手威胁明显，优先较低损失压力。' if
                         analysis.get('forced_discard_risk_first') else
                         '当前威胁证据较弱，保留先单张、再高张的清缺顺序。'))
            selected = next((c for c in forced_options if c['tile'] == tile), {})
    elif (manual := analysis.get('manual_plan')) and manual.get('status') == 'active':
        lines.append('理由：' + human(manual.get('reason') or '按本局人工指定路线选牌。'))
        risk=analysis.get('manual_risk') or {}
        if risk.get('changed'):
            lines.append('风险约束：%s压力%.3f→%s压力%.3f；数值是相对评分，不是点炮概率。' %
                         (human(risk['original_tile']),risk['chosen_pressure'],human(risk['selected_tile']),risk['selected_pressure']))
    elif (analysis.get('fan_width_policy') or {}).get('changed'):
        lines.append('理由：比较下一摸后的活听宽度和基础番值结构，同时限制公开风险评分。')
        lines.append('依据：未见牌包含对手手牌，结构评分不是实际胡率或收益。')
    elif (analysis.get('big_hand_policy') or {}).get('reason_code','').startswith('early_flush'):
        lines.append('理由：'+analysis['big_hand_policy']['reason']+'。')
        lines.append('依据：完整手牌向听与公开相对风险约束，不是胡牌概率或收益预测。')
    elif (analysis.get('big_hand_policy') or {}).get('changed'):
        lines.append('理由：' + analysis['big_hand_policy']['reason'] + '。')
        lines.append('比较范围：仅公开未见库存的一向听活口模型，含对手暗牌，不是实战胡率或完整收益。')
    elif (analysis.get('rl') or {}).get('used'):
        lines.append('理由：训练模型在当前合法候选中排序；下方两摸机会用于辅助核对。')
    elif (analysis.get('continuation_search') or {}).get('changed'):
        lines.append('理由：两摸成胡机会更高，进张、模型牌型价值及当前相对风险均不劣于原建议。')
    elif ((model := analysis.get('continuation_search') or {}).get('complete')
          and model.get('selection_guard') == 'no_dominating_choice' and other
          and (model.get('candidates', {}).get(other['tile']) or {}).get('self_draw_chance', 0)
              > (model.get('candidates', {}).get(tile) or {}).get('self_draw_chance', 0)
          and selected.get('relative_risk', 0) < other.get('relative_risk', 0)):
        lines.append('理由：备选两摸机会较高，但当前风险评分也更高（%.3f对%.3f），保留较低风险出法。' %
                     (other['relative_risk'], selected['relative_risk']))
    elif analysis.get('defensive_escape'):
        if ((analysis.get('safe_retreat') or {}).get('selected')
                or (analysis.get('ready_defense_comparison') or {}).get('selected_retreat')):
            lines.append('理由：' + analysis.get('note', '主动退一向听，打仍未胡对手的共同缺门安全牌。'))
        else:
            lines.append('理由：牌墙将尽且对手威胁高，主动退一向听，降低出牌风险。')
    elif shanten == 0 and (analysis.get('ready_defense_comparison') or {}).get('considered'):
        if analysis['ready_defense_comparison'].get('ready_preserved'):
            lines.append('理由：仍有合法活听，优先保听；在可保听的出牌中比较风险，仍可能点炮。')
        else:
            lines.append('理由：保听收益评分仍高于退听比较，接受当前弃牌风险；该评分未经实战校准。')
    elif analysis.get('value_chase'):
        suit = plan.get('main_suit')
        count = sum((c := tile_code(t)) is not None and c // 9 == suit for t in state.get('hand') or [])
        lines.append('理由：保留%d张%s，兼顾清一色和对子；相同摸牌机会下成牌价值估计更高。' % (count, SUITS[suit]))
    elif (intent := analysis.get('flush_intent')) and intent.get('same_shanten'):
        lines.append('理由：相同向听内保留%s；暗手%d张，加副露按面子计为%d张同门。此为保主色偏好，未算完整追清收益。' %
                     (SUITS[intent['suit']], intent['concealed_tiles'], intent['shape_tiles_including_melds']))
    elif (other and selected.get('loss_pressure') is not None
          and selected.get('loss_pressure', 0) < other.get('loss_pressure', 0)
          and selected.get('window_attack', 0) < other.get('window_attack', 0)):
        hot = [p.get('main_suit') for p in (analysis.get('opponents') or {}).values() if p.get('main_suit')]
        lines.append('理由：%s%s，选择较低风险的出法。' %
                     ('对手疑似%s清一色；' % '、'.join(sorted(set(hot))) if hot else '对手存在威胁；',
                      '保留听牌' if shanten == 0 else '兼顾成牌进度'))
    elif shanten == 0:
        waits = analysis.get('waits') or {}
        lines.append('理由：听%s，共%d张公开未见，综合听口与成牌价值。' %
                     ('、'.join(human(t) for t in waits) or '暂无活听口', sum(waits.values())))
    elif plan.get('route') == 'QIDUI':
        lines.append('理由：保留对子和四张暗手的价值，兼顾七对、龙七对的可行进张。')
    else:
        lines.append('理由：保持当前成牌进度，比较实际未见进张和出牌风险。')
    comparison = analysis.get('ready_defense_comparison') or {}
    retreat = comparison.get('best_retreat')
    ready = comparison.get('best_ready')
    if retreat and ready:
        lines.append('退听对比：打%s退一向听，压力%.3f；保听收益%.3f、压力%.3f。退听收益取0下界，均非实战期望。' %
                     (human(retreat['tile']), retreat['loss_pressure'],
                      ready['window_attack'], ready['loss_pressure']))
    if other and not retreat:
        alternative = human(other['tile'])
        if analysis.get('value_chase'):
            lines.append('备选：%s，%s向听、%s张普通进张；本次优先保主花色的成牌价值。' %
                         (alternative, other.get('shanten'), other.get('live_outs')))
        elif shanten == 0 and other.get('shanten', 0) == 0:
            lines.append('备选：%s可听%d张未见；本次选牌听%d张。' %
                         (alternative, other.get('live_outs', 0), selected.get('live_outs', 0)))
        else:
            lines.append('备选：%s，%s向听、%s张可改善牌。' %
                         (alternative, other.get('shanten'), other.get('live_outs')))
    risk = selected.get('relative_risk')
    if risk is not None:
        lines.append('风险：相对评分%.3f（%s），不是点炮概率。' %
                     (risk, '较高' if risk >= .55 else '中等' if risk >= .3 else '较低'))
    policy = analysis.get('big_hand_policy')
    if policy and not policy.get('changed'):
        lines.append('搏大牌：' + policy['reason'] + '。')
    elif not policy:
        lines.append('提示：当前请求未收到顶部搏大牌设置。')
    return '\n'.join(lines)[:480]

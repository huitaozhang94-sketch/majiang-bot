#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""2026-12-08 出牌记录深度复盘：日志事实层 + 决策层统计"""
import os, re, json, glob
from collections import Counter, defaultdict

BASE = r'D:/MAJIANG/破解'
GAMES = os.path.join(BASE, 'runtime/normal-login/logs/games')
DECIDE = os.path.join(BASE, 'runtime/mj-desktop-three-draw-branch-20261124/srv/decide_log/decide_20261208.jsonl')
OUT = os.path.join(BASE, 'tests/review_20261208_data.json')

# ---------- 1. 对局日志事实层 ----------
games = {}
for path in sorted(glob.glob(os.path.join(GAMES, '*20261208*.log'))):
    text = open(path, encoding='utf-8', errors='replace').read()
    rn = int(re.search(r'round_(\d+)_20261208', os.path.basename(path)).group(1))
    g = {'round': rn, 'file': os.path.basename(path), 'hu_events': [], 'cash': None, 'stats': None}
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.search(r'\[(点炮|自摸)!!!\]\s+(P\d)\s+(?:胡牌|自摸)\s+(\d+[万条筒])(?:\s*\((P\d)放炮\))?', line)
        if m:
            ev = {'kind': m.group(1), 'winner': m.group(2), 'tile': m.group(3), 'loser': m.group(4)}
            mm = re.search(r'\[HuInfo\]\s+(P\d)\s+确认胡牌.*beiShu=(\d+)', lines[i+1] if i+1 < len(lines) else '')
            if mm:
                ev['bei'] = int(mm.group(2))
            g['hu_events'].append(ev)
        m = re.search(r'金币:\s+P0=(\d+)\s+P1=(\d+)\s+P2=(\d+)\s+P3=(\d+)', line)
        if m:
            g['cash'] = [int(x) for x in m.groups()]
        m = re.search(r'\[GameStats\] 本局结束:.*?胜负=(\w+)\s+座位=(\d+)\s+各家得分=(\[[^\]]+\])\s+房间类型=(\S+)\s+结算=(.*)', line)
        if m:
            g['stats'] = {'result': m.group(1), 'seat': int(m.group(2)),
                          'scores': json.loads(m.group(3)), 'room': m.group(4),
                          'settle': m.group(5)}
    games[rn] = g

# ---------- 2. 决策层 ----------
rows = []
for line in open(DECIDE, encoding='utf-8', errors='replace'):
    line = line.strip()
    if not line:
        continue
    try:
        rows.append(json.loads(line))
    except Exception:
        pass

decisions = defaultdict(list)
for r in rows:
    b = r.get('body') or {}
    st = b.get('state') or {}
    resp = r.get('response') or {}
    rn = st.get('round_number')
    if rn is None:
        continue
    a = resp.get('analysis') or {}
    av = [str(x).lower() for x in (b.get('available') or [])]
    decisions[rn].append({
        'ts': r.get('ts'), 'action': resp.get('action_type'), 'tile': resp.get('tile_label'),
        'av': av, 'remain': st.get('remaining_tiles'), 'my_index': st.get('my_index'),
        'shanten': a.get('shanten'), 'route': a.get('route'), 'target_fan': a.get('target_fan'),
        'threat': a.get('threat_level'), 'forced_risk_first': a.get('forced_discard_risk_first'),
        'tile_analysis': a.get('tile_analysis') or {},
        'wait_status': (a.get('wait_inventory') or {}).get('status'),
        'wait_total_unseen': (a.get('wait_inventory') or {}).get('total_unseen'),
        'wait_display': (a.get('wait_inventory') or {}).get('display_text'),
        'waits': (a.get('wait_inventory') or {}).get('waits'),
        'cash_enabled': (a.get('win_cash_status') or {}).get('enabled'),
        'cash_reason': (a.get('win_cash_status') or {}).get('reason_code'),
        'own_cash': (a.get('own_turn_cash_status') or {}).get('status'),
        'disable_risk_penalty': b.get('disable_risk_penalty'),
        'note': a.get('note'), 'explanation': a.get('explanation'),
        'chance': a.get('chance_analysis'),
    })

# ---------- 3. 每局汇总 ----------
summary = []
for rn in sorted(games):
    g = games[rn]
    d = decisions.get(rn, [])
    disc = [x for x in d if x['action'] == 'discard']
    waits = [x for x in disc if x['shanten'] == 0]
    hu_offered = len([x for x in d if 'hu' in x['av']])
    hu_taken = len([x for x in d if x['action'] in ('hu', 'zimo')])
    peng_offered = len([x for x in d if 'peng' in x['av']])
    peng_taken = len([x for x in d if x['action'] == 'peng'])
    gang_offered = len([x for x in d if 'gang' in x['av']])
    gang_taken = len([x for x in d if x['action'] == 'gang'])
    guo = len([x for x in d if x['action'] == 'guo'])
    route = Counter(x['route'] for x in disc)
    fan = Counter(x['target_fan'] for x in disc)
    # 弃牌风险：选中牌的 deal_in_risk 与最小风险对比
    risk_cases = []
    for x in disc:
        ta = x['tile_analysis']
        if not ta:
            continue
        sel = None
        for k, v in ta.items():
            if x['tile'] and str(x['tile']).replace('Tile(', '').replace(')', '').replace(',', '').replace(' ', '').lower() in k.replace('Tile(', '').replace(')', '').replace(',', '').replace(' ', '').lower():
                sel = (k, v)
                break
        if not sel and len(ta) == 1:
            sel = list(ta.items())[0]
        if not sel:
            continue
        risks = [(k, v.get('deal_in_risk')) for k, v in ta.items() if isinstance(v.get('deal_in_risk'), (int, float))]
        if not risks or sel[1].get('deal_in_risk') is None:
            continue
        mn = min(risks, key=lambda z: z[1])
        risk_cases.append({'ts': x['ts'], 'remain': x['remain'], 'selected': sel[0],
                           'risk': sel[1]['deal_in_risk'], 'safest': mn[0], 'min_risk': mn[1],
                           'forced': x['forced_risk_first'], 'threat': x['threat']})
    risky = [c for c in risk_cases if c['risk'] - c['min_risk'] > 0.05]
    ting_detail = []
    for x in waits[:6]:
        ting_detail.append({'remain': x['remain'], 'tile': x['tile'], 'status': x['wait_status'],
                            'unseen': x['wait_total_unseen'], 'display': x['wait_display'],
                            'chance': x['chance']})
        if len(ting_detail) >= 3:
            break
    my_indices = Counter(str(x['my_index']) for x in d).most_common(3)
    stt = g['stats'] or {}
    seat = stt.get('seat')
    scores = stt.get('scores') or [0, 0, 0, 0]
    my_net = scores[seat] if seat is not None and seat < len(scores) else None
    evs = g['hu_events']
    my_hu = [e for e in evs if e['winner'] == 'P%d' % seat] if seat is not None else []
    my_dianpao = [e for e in evs if e['loser'] == 'P%d' % seat] if seat is not None else []
    summary.append({
        'round': rn, 'seat': seat, 'my_indices': my_indices,
        'ting_detail': ting_detail,
        'result': stt.get('result'), 'net': my_net,
        'scores': scores, 'room': stt.get('room'), 'events': evs,
        'my_hu': my_hu, 'my_dianpao': my_dianpao,
        'decisions': len(d), 'discards': len(disc), 'peng': '%d/%d' % (peng_taken, peng_offered),
        'gang': '%d/%d' % (gang_taken, gang_offered), 'guo': guo,
        'hu': '%d/%d' % (hu_taken, hu_offered),
        'first_ting_remain': waits[0]['remain'] if waits else None,
        'ting_decisions': len(waits),
        'routes': dict(route), 'target_fans': dict(fan),
        'risk_cases': len(risk_cases), 'risky': risky[:8], 'risky_n': len(risky),
        'cash_enabled': sum(1 for x in d if x['cash_enabled'] is True),
        'cash_disabled': sum(1 for x in d if x['cash_enabled'] is False),
        'cash_reason': Counter(x['cash_reason'] for x in d).most_common(4),
        'own_cash': Counter(x['own_cash'] for x in d).most_common(4),
        'disable_risk_penalty': Counter(str(x['disable_risk_penalty']) for x in d).most_common(3),
    })

# ---------- 4. 全局 ----------
all_d = [x for v in decisions.values() for x in v]
global_stats = {
    'total_decisions': len(all_d),
    'actions': Counter(x['action'] for x in all_d).most_common(),
    'routes': Counter(x['route'] for x in all_d if x['action'] == 'discard').most_common(),
    'target_fans': Counter(str(x['target_fan']) for x in all_d if x['action'] == 'discard').most_common(),
    'cash_enabled': sum(1 for x in all_d if x['cash_enabled'] is True),
    'cash_disabled': sum(1 for x in all_d if x['cash_enabled'] is False),
    'cash_reasons': Counter(x['cash_reason'] for x in all_d).most_common(6),
    'own_cash': Counter(x['own_cash'] for x in all_d).most_common(6),
    'risk_penalty_disabled': sum(1 for x in all_d if x['disable_risk_penalty'] is True),
    'net_sum': sum((s['net'] or 0) for s in summary),
    'win_rounds': sum(1 for s in summary if (s['net'] or 0) > 0),
    'lose_rounds': sum(1 for s in summary if (s['net'] or 0) < 0),
}

payload = {'summary': summary, 'global': global_stats,
           'decision_counts': {str(k): len(v) for k, v in decisions.items()}}
json.dump(payload, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=2, default=str)

print('=== 全局 ===')
for k, v in global_stats.items():
    print(k, v)
print('\n=== 逐局 ===')
for s in summary:
    print('R%-2d seat=%s idx=%s %s net=%s hu=%s dianpao=%s first_ting=%s ting_n=%s disc=%s peng=%s gang=%s guo=%s fan=%s risky=%s/%s' % (
        s['round'], s['seat'], s['my_indices'], s['result'], s['net'], len(s['my_hu']), len(s['my_dianpao']),
        s['first_ting_remain'], s['ting_decisions'], s['discards'], s['peng'], s['gang'], s['guo'],
        s['target_fans'], s['risky_n'], s['risk_cases']))
    for e in s['events']:
        print('    ', e)
    for t in s['ting_detail'][:2]:
        print('    TING remain=%s tile=%s status=%s unseen=%s chance=%s' % (
            t['remain'], t['tile'], t['status'], t['unseen'],
            (t['chance'] or {}).get('selected')))
    for c in s['risky'][:3]:
        print('    RISK remain=%s %s %.3f vs %s %.3f forced=%s' % (
            c['remain'], c['selected'], c['risk'], c['safest'], c['min_risk'], c['forced']))
print('\n数据文件:', OUT)

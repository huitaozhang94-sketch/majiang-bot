#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""四川麻将牌型分析器 CLI v2

用法:
  python mj_cli.py "123万 456万 789万 123条 5条"
  python mj_cli.py "1万 2万 3万" --meld 2         # 指定副露组数
  python mj_cli.py --interactive                   # 交互模式
  python mj_cli.py --batch samples.json            # 批量（[{hand, meld_k}]）
  python mj_cli.py "..." --json                    # 输出 JSON
"""
import sys
import os
import json
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mj_engine import (
    parse_hand, tile_name, is_hu, xiangting, meld_k_from_count,
    waits_by_discard, best_discards, calc_fan, check_dingque,
    counts_of, shanten_display
)

BANNER = """四川麻将牌型分析器 v2
  向听 · 听牌 · 出牌推荐 · 番型"""


def analyze(hand_str: str, meld_k=None, dingque=None) -> dict:
    hand = parse_hand(hand_str)
    if not hand:
        return {'error': '无法解析手牌，请检查格式（如 "1万 2万 3条" 或 "123万456条"）'}
    if meld_k is None:
        meld_k = meld_k_from_count(len(hand))
    total = len(hand) + 3 * meld_k
    cnt = counts_of(hand)

    r = {
        'hand': [tile_name(c) for c in hand],
        'n': len(hand),
        'meld_k': meld_k,
        'total': total,
        'valid_size': total in (13, 14),
        'suit_counts': {'万': sum(cnt[0:9]), '筒': sum(cnt[9:18]), '条': sum(cnt[18:27])},
        'dingque': check_dingque(hand, dingque),
    }
    if not r['valid_size']:
        return r

    r['is_hu'] = total == 14 and is_hu(hand, meld_k)
    r['xiangting'] = xiangting(hand, meld_k)
    r['fan'] = calc_fan(hand, meld_k)

    if total == 13:
        waits = waits_by_discard(hand, meld_k).get(-1, [])
        r['waits'] = []
        for t in waits:
            h14 = sorted(hand + [t])
            f = calc_fan(h14, meld_k)
            r['waits'].append({
                'tile': tile_name(t),
                'remaining': 4 - cnt[t],
                'fan': f['fan'],
                'name': f['name'],
            })
    elif total == 14 and not r['is_hu']:
        r['discards'] = best_discards(hand, meld_k)
    return r


def fmt(r: dict) -> str:
    if 'error' in r:
        return f"[错误] {r['error']}"
    L = [BANNER, '']
    L.append(f"手牌 {r['n']} 张 · 副露 {r['meld_k']} 组 · 合计 {r['total']} 张")
    L.append(' '.join(r['hand']))
    sc = r['suit_counts']
    L.append(f"花色  万 {sc['万']}  筒 {sc['筒']}  条 {sc['条']}")
    dq = r['dingque']
    if dq['suit_kinds'] < 3:
        L.append(f"缺一门 ✓  定缺建议 {dq['suggest']}")
    else:
        L.append(f"定缺建议 {dq['suggest']}（打光该花色 {sc[dq['suggest']]} 张）")
    L.append('')

    if not r['valid_size']:
        L.append(f"⚠ 合计 {r['total']} 张不是合法牌数（应为 13 或 14），请调整副露组数。")
        return '\n'.join(L)

    if r['is_hu']:
        L.append('★ 已经胡牌')
    elif r['total'] == 13:
        xt = r['xiangting']
        L.append('★ 听牌（0 向听）' if xt == 0 else f"向听 {xt}（还差 {xt} 张进听）")
        if r.get('waits'):
            L.append(f"听牌 {len(r['waits'])} 种:")
            for w in r['waits']:
                L.append(f"   听 {w['tile']}  剩 {w['remaining']} 枚  →  {w['fan']} 番 [{w['name']}]")
    else:
        ds = r.get('discards') or []
        ba = ds[0]['xiangting_after'] if ds else r['xiangting']
        L.append('★ 出牌后即可听牌' if ba == 0 else f"打牌后 {ba} 向听")
        if ds:
            L.append('出牌推荐:')
            for i, o in enumerate(ds[:6]):
                mark = '★' if i == 0 else ' '
                s = f"  {mark} 打 {o['tile_name']} → 向听 {o['xiangting_after']}"
                if o['n_ting']:
                    s += f"  听 {o['n_ting']} 种 ({', '.join(o['ting_tiles'][:8])})"
                    if o['fan_after']:
                        s += f"  {o['fan_after']}"
                elif o['ukeire']:
                    s += f"  进张 {o['ukeire']} 张"
                L.append(s)

    f = r['fan']
    L.append('')
    L.append(f"牌型  {f['name']}  {f['fan']} 番" if r['total'] == 14 else f"牌型倾向  {f['name']}")
    dec = f.get('decomp')
    if dec and dec.get('melds'):
        parts = []
        for kind, st in sorted(dec['melds'], key=lambda x: x[1]):
            parts.append(tile_name(st) + ('刻' if kind == '刻'
                                          else tile_name(st + 1) + tile_name(st + 2)))
        L.append(f"拆解  {' + '.join(parts)} + {dec['pair']} 作将")
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description='四川麻将牌型分析器')
    ap.add_argument('hand', nargs='?', help='手牌，如 "123万 456万 789万 123条 5条"')
    ap.add_argument('-i', '--interactive', action='store_true', help='交互模式')
    ap.add_argument('-b', '--batch', help='批量分析 JSON: [{hand, meld_k}]')
    ap.add_argument('-m', '--meld', type=int, default=None, help='副露组数 0-4')
    ap.add_argument('-q', '--dingque', default=None, help='已定缺花色 万/筒/条')
    ap.add_argument('--json', action='store_true', help='输出 JSON')
    a = ap.parse_args()

    if a.batch:
        with open(a.batch, encoding='utf-8') as fp:
            data = json.load(fp)
        out = []
        for it in data:
            out.append(analyze(it.get('hand', ''), it.get('meld_k', a.meld)))
        p = a.batch.rsplit('.', 1)[0] + '_result.json'
        with open(p, 'w', encoding='utf-8') as fp:
            json.dump(out, fp, ensure_ascii=False, indent=1)
        print(f'已分析 {len(out)} 手 → {p}')
        return

    if a.interactive:
        print(BANNER)
        print('输入手牌（如 123万456万789万123条5条），空行或 q 退出\n')
        while True:
            try:
                s = input('手牌> ').strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not s or s.lower() == 'q':
                break
            print(fmt(analyze(s, a.meld, a.dingque)))
            print()
        return

    if not a.hand:
        ap.print_help()
        return
    r = analyze(a.hand, a.meld, a.dingque)
    print(json.dumps(r, ensure_ascii=False, indent=1) if a.json else fmt(r))


if __name__ == '__main__':
    main()
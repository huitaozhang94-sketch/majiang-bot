#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""准确率验证脚本 —— 用真实对局标注数据复核引擎

数据来源：decoder.log / weile-bot.log（真实对局）提取的样本
  real_samples_clean.json : 414 条「手牌 → 服务端向听标注」
  discard_strategy.json   : 227 条「14张手牌 → 机器人实际出牌」

用法：python verify.py [samples.json]
"""
import sys
import os
import json
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mj_engine as E

DATA_DIR = r'C:\Tools\RE\out_nuitka'
SAMPLES = os.path.join(DATA_DIR, 'real_samples_clean.json')
DISCARDS = os.path.join(DATA_DIR, 'discard_strategy.json')


def test_shanten(path=SAMPLES):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    strict_ok = strict_tot = shifted_ok = 0
    diffs = []
    for s in data:
        h = E.parse_hand(s['hand'])
        n = len(h)
        k = E.meld_k_from_count(n)
        if n + 3 * k not in (13, 14):
            continue
        exp = s['ting']
        strict_tot += 1
        got = E.xiangting(h, k)
        if got == exp:
            strict_ok += 1
            shifted_ok += 1
            continue
        # 14 张：服务端记录的可能是「打出某张后」的向听（帧错位）
        if n + 3 * k == 14:
            for dsc in set(h):
                h13 = list(h)
                h13.remove(dsc)
                if E.xiangting(h13, k) == exp:
                    shifted_ok += 1
                    break
        diffs.append((got - exp, s['hand'], exp, got))

    print('=' * 58)
    print('向听数测试（服务端标注为 ground truth）')
    print('=' * 58)
    print(f'  样本数            {strict_tot}')
    print(f'  严格匹配          {strict_ok}/{strict_tot}  = {100*strict_ok/strict_tot:.1f}%')
    print(f'  修正帧错位后      {shifted_ok}/{strict_tot}  = {100*shifted_ok/strict_tot:.1f}%')
    print('  （帧错位：服务端记录的是打牌后的向听，截图打印的是摸牌后手牌）')
    if diffs:
        print(f'\n  剩余偏差 {len(diffs)} 条（多数为标注噪声）：')
        for d, hand, exp, got in diffs[:8]:
            print(f'    {d:+d}  标注 {exp} 引擎 {got}  | {hand}')
    return strict_ok, strict_tot, shifted_ok


def test_discards(path=DISCARDS):
    if not os.path.exists(path):
        return
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    hit = tot = 0
    misses = []
    for s in data:
        h = E.parse_hand(s['hand'].replace(',', ' '))
        k = s.get('k', E.meld_k_from_count(len(h)))
        if len(h) + 3 * k != 14:
            continue
        opts = E.best_discards(h, k, with_ukeire=False)
        if not opts:
            continue
        nm = s['discard'].replace(' ', '')
        if nm[-1] not in E.SUIT_OFFSET or not nm[0].isdigit():
            continue
        code = E.SUIT_OFFSET[nm[-1]] + int(nm[0]) - 1
        if code not in h:
            continue
        h2 = list(h)
        h2.remove(code)
        tot += 1
        if E.xiangting(h2, k) == opts[0]['xiangting_after']:
            hit += 1
        else:
            misses.append((s['hand'], s['discard'],
                           E.xiangting(h2, k), opts[0]['xiangting_after']))
    print()
    print('=' * 58)
    print('出牌策略测试（机器人真实出牌为参照）')
    print('=' * 58)
    print(f'  样本数            {tot}')
    print(f'  匹配最优向听      {hit}/{tot}  = {100*hit/tot:.1f}%')
    if misses:
        print(f'\n  不一致 {len(misses)} 条（机器人存在番型保持等非纯向听策略）：')
        for hand, dsc, act, best in misses[:5]:
            print(f'    实际打{dsc} 向听{act} / 最优{best}  | {hand[:40]}')


def test_selftest():
    print()
    print('=' * 58)
    print('引擎自测')
    print('=' * 58)
    import subprocess
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), 'mj_engine.py')],
                       capture_output=True, text=True, encoding='utf-8')
    for line in (r.stdout or '').strip().split('\n'):
        print('  ' + line)
    return r.returncode == 0


if __name__ == '__main__':
    if not os.path.exists(SAMPLES):
        print(f'[跳过] 未找到标注数据 {SAMPLES}')
        print('       该文件来自逆向后提取的真实对局日志，无则只跑引擎自测。')
        test_selftest()
        sys.exit(0)
    p = sys.argv[1] if len(sys.argv) > 1 else SAMPLES
    test_shanten(p)
    test_discards()
    ok = test_selftest()
    sys.exit(0 if ok else 1)
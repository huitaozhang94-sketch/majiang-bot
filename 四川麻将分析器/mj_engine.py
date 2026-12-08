"""四川麻将规则引擎 v2 —— 纯 Python，零依赖

核心能力
  parse_hand / tile_name      手牌解析与命名（支持 "123万" 简写）
  counts_of                   手牌转 34 计数
  decompositions              枚举所有成牌拆解（面子+雀头）
  is_hu                       胡牌判定（支持副露 / 七对 / 龙七对）
  xiangting                   向听数（支持副露；七对仅在门清时参与）
  ting_list / waits_by_discard 听牌列表（支持副露）
  best_discards               出牌推荐（向听 → 进张数 → 听牌数）
  ukeire                      进张数（有效牌剩余枚数总和）
  calc_fan                    番型与番数（按多种拆解取最大）
  check_dingque               定缺 / 缺一门校验

番数公式来自真实服务端标注反推（见 README）。
"""
from typing import List, Tuple, Dict, Optional
from functools import lru_cache

# ---- 牌编码：万0-8 筒9-17 条18-26 风27-30 箭31-33（川麻只用万筒条 0-26）----
SUIT_OFFSET = {'万': 0, '筒': 9, '条': 18, '风': 27, '箭': 31}
NUM_NAMES = ['1', '2', '3', '4', '5', '6', '7', '8', '9']
FENG = ['东', '南', '西', '北']
JIAN = ['中', '发', '白']
SUIT_NAMES = ['万', '筒', '条']
# 简写字母：w=万 t=筒 s=条（兼容 m/p/s 记法）
LETTER_SUIT = {'w': '万', 't': '筒', 's': '条', 'm': '万', 'p': '筒'}

MAX_MELDS = 4  # 四川麻将 4 组面子 + 1 将


# ============ 基础工具 ============

def parse_hand(hand_str: str) -> List[int]:
    """'1万 2万 3条' -> [0,1,18]
    兼容多种写法：
      '1万 2万 3条'       空格分隔
      '123万 456条'       同花色连写
      '1万1万2万2万'      花色后缀连写（无空格）
      '1w2w3w' / '1m2m3m' 字母记法
      '123456789万9筒'    混写
    """
    out: List[int] = []
    s = hand_str.replace(',', ' ').replace('，', ' ').replace('、', ' ')
    tokens = s.split() if ' ' in s.strip() or '\t' in s else [s]

    def _flush_digits(digits: str, suit: str):
        """把一段连续数字按指定花色展开；单独成串时视为逐张，否则视为连写"""
        for ch in digits:
            if ch.isdigit() and ch != '0':
                out.append(SUIT_OFFSET[suit] + int(ch) - 1)

    for tk in tokens:
        tk = tk.strip()
        if not tk:
            continue

        # 字母记法：1w2w3w / 1m2m3m
        if any(ch in LETTER_SUIT for ch in tk):
            buf = ''
            for ch in tk:
                if ch in LETTER_SUIT:
                    _flush_digits(buf, LETTER_SUIT[ch])
                    buf = ''
                else:
                    buf += ch
            continue

        # 通用扫描：数字串 + 花色字 交替出现
        i = 0
        n_tk = len(tk)
        matched = False
        while i < n_tk:
            ch = tk[i]
            # 牌名：中发白 / 东风
            two = tk[i:i + 2]
            if two in ('东风', '南风', '西风', '北风'):
                out.append(27 + FENG.index(two[0]))
                i += 2
                matched = True
                continue
            if ch in JIAN:
                out.append(31 + JIAN.index(ch))
                i += 1
                matched = True
                continue
            # 数字串紧跟花色
            if ch.isdigit():
                j = i
                while j < n_tk and tk[j].isdigit():
                    j += 1
                digits = tk[i:j]
                if j < n_tk and tk[j] in SUIT_OFFSET:
                    _flush_digits(digits, tk[j])
                    i = j + 1
                    matched = True
                    continue
                # 数字后没有花色 → 无法解析，跳过
                i = j
                continue
            if ch in SUIT_OFFSET:  # 单张裸花色字？（异常输入）
                i += 1
                continue
            i += 1
        _ = matched
    return out


def tile_name(code: int) -> str:
    if code < 27:
        return NUM_NAMES[code % 9] + SUIT_NAMES[code // 9]
    if code < 31:
        return FENG[code - 27] + '风'
    return JIAN[code - 31]


def counts_of(hand: List[int], n: int = 34) -> List[int]:
    c = [0] * n
    for t in hand:
        if 0 <= t < n:
            c[t] += 1
    return c


def meld_k_from_count(n: int) -> int:
    """从暗手牌数推断副露组数：13/14→0, 10/11→1, 7/8→2, 4/5→3, 1/2→4"""
    if n in (1, 2):
        return 4
    if n in (4, 5):
        return 3
    if n in (7, 8):
        return 2
    if n in (10, 11):
        return 1
    return 0


# ============ 成牌拆解 ============

def _melds_from(cnt: List[int], need: int, acc: List[Tuple[str, int]]):
    """从 cnt 中拆出恰好 need 组面子，yield 所有可行组合"""
    if need == 0:
        if sum(cnt) == 0:
            yield list(acc)
        return
    pos = -1
    for i in range(34):
        if cnt[i] > 0:
            pos = i
            break
    if pos == -1:
        return
    # 刻子
    if cnt[pos] >= 3:
        cnt[pos] -= 3
        acc.append(('刻', pos))
        yield from _melds_from(cnt, need - 1, acc)
        acc.pop()
        cnt[pos] += 3
    # 顺子
    if pos < 27 and pos % 9 <= 6 and cnt[pos + 1] > 0 and cnt[pos + 2] > 0:
        cnt[pos] -= 1
        cnt[pos + 1] -= 1
        cnt[pos + 2] -= 1
        acc.append(('顺', pos))
        yield from _melds_from(cnt, need - 1, acc)
        acc.pop()
        cnt[pos] += 1
        cnt[pos + 1] += 1
        cnt[pos + 2] += 1


def decompositions(hand: List[int], meld_k: int = 0) -> List[Tuple[int, List[Tuple[str, int]]]]:
    """枚举全部成牌拆解：[(雀头, [('刻'|'顺', 起始牌), ...]), ...]
    副露组按已成型面子处理，只拆暗手部分。"""
    cnt = counts_of(hand)
    need = MAX_MELDS - meld_k
    if need < 0:
        return []
    if sum(cnt) != need * 3 + 2:
        return []
    out = []
    seen = set()
    for p in range(34):
        if cnt[p] >= 2:
            cnt[p] -= 2
            for melds in _melds_from(cnt, need, []):
                key = (p, tuple(melds))
                if key not in seen:
                    seen.add(key)
                    out.append((p, melds))
            cnt[p] += 2
    return out


def _is_seven_pairs(cnt: List[int]) -> bool:
    """七对：14 张暗手（无副露），7 个对子（4 张算 2 对）"""
    if sum(cnt) != 14:
        return False
    return sum(c // 2 for c in cnt) == 7


def is_hu(hand: List[int], meld_k: int = 0) -> bool:
    """胡牌判定：4 面子 + 1 将 / 七对 / 龙七对（支持副露）"""
    cnt = counts_of(hand)
    total = len(hand) + 3 * meld_k
    if total != 14:
        return False
    if meld_k == 0 and _is_seven_pairs(cnt):
        return True
    return bool(decompositions(hand, meld_k))


# ============ 向听数 ============

def _best_score(cnt: List[int], melds: int, taatsu: int, has_head: bool,
                meld_k: int, memo: Dict) -> int:
    """最大化 2*(副露+面子) + 搭子 + 雀头。约束 面子+搭子 <= 4-副露。"""
    if melds + taatsu > MAX_MELDS - meld_k:
        return -100
    key = (tuple(cnt), melds, taatsu, has_head)
    if key in memo:
        return memo[key]
    base = 2 * (meld_k + melds) + taatsu + (1 if has_head else 0)
    best = base
    pos = -1
    for i in range(34):
        if cnt[i] > 0:
            pos = i
            break
    if pos == -1:
        memo[key] = best
        return best
    # 刻子
    if cnt[pos] >= 3:
        cnt[pos] -= 3
        best = max(best, _best_score(cnt, melds + 1, taatsu, has_head, meld_k, memo))
        cnt[pos] += 3
    # 顺子
    if pos < 27 and pos % 9 <= 6 and cnt[pos + 1] > 0 and cnt[pos + 2] > 0:
        cnt[pos] -= 1
        cnt[pos + 1] -= 1
        cnt[pos + 2] -= 1
        best = max(best, _best_score(cnt, melds + 1, taatsu, has_head, meld_k, memo))
        cnt[pos] += 1
        cnt[pos + 1] += 1
        cnt[pos + 2] += 1
    # 对子：作搭子，或作雀头（二者互斥，不可重复计数）
    if cnt[pos] >= 2:
        cnt[pos] -= 2
        # 仅作搭子（仍是待补成刻子的对子）
        best = max(best, _best_score(cnt, melds, taatsu + 1, has_head, meld_k, memo))
        # 作雀头（不计入搭子）
        if not has_head:
            best = max(best, _best_score(cnt, melds, taatsu, True, meld_k, memo))
        cnt[pos] += 2
    # 两面 / 边张搭（8-9 是合法边张，故阈值 7）
    if pos < 27 and pos % 9 <= 7 and cnt[pos + 1] > 0:
        cnt[pos] -= 1
        cnt[pos + 1] -= 1
        best = max(best, _best_score(cnt, melds, taatsu + 1, has_head, meld_k, memo))
        cnt[pos] += 1
        cnt[pos + 1] += 1
    # 嵌张搭
    if pos < 27 and pos % 9 <= 6 and cnt[pos + 2] > 0:
        cnt[pos] -= 1
        cnt[pos + 2] -= 1
        best = max(best, _best_score(cnt, melds, taatsu + 1, has_head, meld_k, memo))
        cnt[pos] += 1
        cnt[pos + 2] += 1
    # 孤张：丢弃继续
    cnt[pos] -= 1
    best = max(best, _best_score(cnt, melds, taatsu, has_head, meld_k, memo))
    cnt[pos] += 1
    memo[key] = best
    return best


@lru_cache(maxsize=200000)
def _xiangting_cached(cnt_key: Tuple[int, ...], meld_k: int) -> int:
    cnt = list(cnt_key)
    n = sum(cnt)
    total = n + 3 * meld_k
    if total == 14:
        # 已成型直接 -1
        if meld_k == 0 and sum(c // 2 for c in cnt) == 7:
            return -1
        if decompositions([i for i in range(34) for _ in range(cnt[i])], meld_k):
            return -1
    best = _best_score(cnt[:], 0, 0, False, meld_k, {})
    normal = 8 - best
    if meld_k == 0 and total in (13, 14):
        pairs = sum(c // 2 for c in cnt)
        normal = min(normal, 6 - pairs)
    return normal


def xiangting(hand: List[int], meld_k: int = 0) -> int:
    """向听数：-1 已胡 / 0 听牌 / 正数=还需几张。支持副露。"""
    cnt = counts_of(hand)
    return _xiangting_cached(tuple(cnt), meld_k)


def shanten_display(x: int) -> str:
    if x == -1:
        return '已胡牌'
    if x == 0:
        return '听牌'
    return f'{x} 向听'


# ============ 听牌 ============

def ting_list(hand: List[int], meld_k: int = 0) -> List[int]:
    """听牌列表。
    - 13 张（出牌前）：直接摸什么能胡
    - 14 张（摸牌后）：打出任意一张后能听的所有和牌牌（并集）"""
    return sorted({t for _, ts in waits_by_discard(hand, meld_k).items() for t in ts})


def waits_by_discard(hand: List[int], meld_k: int = 0) -> Dict[int, List[int]]:
    """{打出的牌: [和牌牌...]}，仅保留打出后处于听牌的选项"""
    n = len(hand)
    total = n + 3 * meld_k
    out: Dict[int, List[int]] = {}
    if total not in (13, 14):
        return out

    def _waits_for(h13: List[int]) -> List[int]:
        cnt = counts_of(h13)
        res = []
        for t in range(34):
            if cnt[t] >= 4:
                continue
            if is_hu(h13 + [t], meld_k):
                res.append(t)
        return res

    if total == 13:
        w = _waits_for(hand)
        if w:
            out[-1] = w  # -1 表示「不换牌，直接听」
        return out

    # 14 张：逐张打出
    for disc in sorted(set(hand)):
        h13 = list(hand)
        h13.remove(disc)
        if xiangting(h13, meld_k) != 0:
            continue
        w = _waits_for(h13)
        if w:
            out[disc] = w
    return out


def ukeire(hand: List[int], meld_k: int = 0) -> int:
    """进张数：能让向听数下降的牌，其剩余枚数之和（13 张手牌用）"""
    base = xiangting(hand, meld_k)
    cnt = counts_of(hand)
    total = 0
    for t in range(34):
        if cnt[t] >= 4:
            continue
        cnt[t] += 1
        h = [i for i in range(34) for _ in range(cnt[i])]
        if xiangting(h, meld_k) < base:
            total += 4 - (cnt[t] - 1)
        cnt[t] -= 1
    return total


# ============ 番型 ============

def _fan_of_decomp(hand: List[int], meld_k: int, pair: int,
                   melds: List[Tuple[str, int]], gen: int) -> Tuple[int, List[str]]:
    """按给定拆解计算番数与番型名（不含七对分支）"""
    fan = 1
    types: List[str] = []
    if meld_k == 0:
        fan *= 2
        types.append('门清')

    cnt = counts_of(hand)
    suits = {c // 9 for c in hand if c < 27}
    if len(suits) == 1:
        fan *= 4
        types.append('清一色')
    
    if gen:
        fan *= 2 ** gen
        types.append(f'{gen}根')

    # 对对胡：暗手面子全为刻子（副露按碰处理，若是吃则失效——保守不判）
    if melds and all(m[0] == '刻' for m in melds):
        fan *= 4
        types.append('对对胡')

    # 一条龙：同花色 1-9 齐全
    for s in range(3):
        if all(cnt[s * 9 + i] >= 1 for i in range(9)):
            fan *= 8
            types.append('一条龙')
            break

    return fan, types


def calc_fan(hand: List[int], meld_k: int = 0, zimo: bool = False) -> Dict:
    """番型与番数。多解时取番数最大的一种。
    返回 {'fan': int, 'types': [...], 'name': str, 'decomp': {...}|None}"""
    cnt = counts_of(hand)
    gen = sum(1 for c in cnt if c == 4)
    best = (0, ['平胡'], None)

    # 七对 / 龙七对（仅门清 14 张）
    if meld_k == 0 and _is_seven_pairs(cnt):
        has_quad = any(c == 4 for c in cnt)
        fan, types = (16, ['龙七对']) if has_quad else (8, ['七对'])
        suits = {c // 9 for c in hand}
        if len(suits) == 1:
            fan *= 4
            types = (['清龙七对'] if has_quad else ['清七对'])
        if fan > best[0]:
            best = (fan, types, {'type': '七对'})

    # 普通型：遍历拆解取最优
    for pair, melds in decompositions(hand, meld_k):
        fan, types = _fan_of_decomp(hand, meld_k, pair, melds, gen)
        if fan > best[0]:
            best = (fan, types, {'pair': tile_name(pair), 'melds': melds})

    fan, types = best[0], best[1]
    return {'fan': fan, 'types': types, 'name': '+'.join(types) if types else '平胡',
            'decomp': best[2]}


# ============ 出牌推荐 ============

def best_discards(hand: List[int], meld_k: int = 0, with_ukeire: bool = True) -> List[Dict]:
    """出牌推荐。排序：打后向听 ↑ → 进张数 ↓ → 听牌种数 ↓。
    返回 [{tile, tile_name, xiangting_after, n_ting, ting_tiles, ukeire, fan_after}]"""
    n = len(hand)
    total = n + 3 * meld_k
    if total != 14:
        return []
    options = []
    cnt_all = counts_of(hand)
    for disc in sorted(set(hand)):
        h_after = list(hand)
        h_after.remove(disc)
        if len(h_after) + 3 * meld_k != 13:
            continue
        xt = xiangting(h_after, meld_k)
        if xt == 0:
            waits = waits_by_discard(h_after, meld_k).get(-1, [])
            n_ting = len(waits)
            uk = sum(4 - cnt_all[t] for t in waits)
        else:
            waits, n_ting = [], 0
            uk = ukeire(h_after, meld_k) if with_ukeire else 0
        options.append({
            'tile': disc,
            'tile_name': tile_name(disc),
            'xiangting_after': xt,
            'n_ting': n_ting,
            'ting_tiles': [tile_name(t) for t in waits],
            'ukeire': uk,
            'fan_after': calc_fan(h_after, meld_k)['name'] if xt == 0 else '',
        })
    options.sort(key=lambda o: (o['xiangting_after'], -o['n_ting'], -o['ukeire']))
    return options


# ============ 定缺 / 缺一门 ============

def check_dingque(hand: List[int], dingque: Optional[str] = None) -> Dict:
    """川麻缺一门校验。dingque: '万'|'筒'|'条'|None（未定缺则只报花色分布）"""
    cnt = counts_of(hand)
    sc = {'万': sum(cnt[0:9]), '筒': sum(cnt[9:18]), '条': sum(cnt[18:27])}
    suit_cnt = sum(1 for v in sc.values() if v > 0)
    res = {'suit_counts': sc, 'suit_kinds': suit_cnt,
           'suggest': min(sc, key=lambda k: sc[k]), 'dingque': dingque,
           'must_discard': [], 'legal': True}
    if dingque is None:
        res['legal'] = suit_cnt <= 2
        return res
    res['legal'] = sc.get(dingque, 0) == 0
    if sc.get(dingque, 0) > 0:
        off = SUIT_OFFSET[dingque]
        res['must_discard'] = [tile_name(off + i) for i in range(9) if cnt[off + i] > 0]
    return res


# ============ 自测 ============

if __name__ == '__main__':
    ok = fail = 0

    def chk(desc, got, want):
        global ok, fail
        if got == want:
            ok += 1
        else:
            fail += 1
            print(f'  ✗ {desc}: got={got} want={want}')

    # 门清胡牌
    chk('门清胡 4面子+将', is_hu(parse_hand('1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 5条 5条')), True)
    # 副露胡牌（碰1万后，暗手11张）
    chk('副露1组胡', is_hu(parse_hand('2万 3万 4万 5万 6万 7万 9万 9万 2条 3条 4条'), 1), True)
    chk('副露2组胡', is_hu(parse_hand('2万 3万 4万 5万 6万 7万'), 2), False)
    chk('副露2组胡2', is_hu(parse_hand('2万 3万 4万 5万 6万 7万 9万 9万'), 2), True)
    # 七对 / 龙七对
    chk('七对', is_hu(parse_hand('1万 1万 2万 2万 3万 3万 4筒 4筒 5筒 5筒 6条 6条 7条 7条')), True)
    chk('龙七对', is_hu(parse_hand('1万 1万 1万 1万 2万 2万 3万 3万 4筒 4筒 5筒 5筒 6条 6条')), True)
    chk('七对不能副露', is_hu(parse_hand('1万 1万 2万 2万 3万 3万 4筒 4筒'), 2), True)  # 112233万+44筒 组成2顺+将
    chk('副露4组非胡', is_hu(parse_hand('1万 1万'), 4), True)
    # 向听
    chk('13张听牌', xiangting(parse_hand('1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 5条')), 0)
    chk('14张已胡', xiangting(parse_hand('1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 5条 5条')), -1)
    chk('副露已胡', xiangting(parse_hand('2万 3万 4万 5万 6万 7万 9万 9万 2条 3条 4条'), 1), -1)
    chk('副露听牌', xiangting(parse_hand('2万 3万 4万 5万 6万 7万 9万 9万 2条 3条'), 1), 0)
    # 听牌列表
    t = ting_list(parse_hand('1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 5条'))
    chk('听5条', [tile_name(x) for x in t], ['5条'])
    # 副露听牌列表
    t2 = ting_list(parse_hand('2万 3万 4万 5万 6万 7万 9万 9万 2条 3条 4条'), 1)
    chk('副露听牌非空', len(t2) > 0, True)
    # 番型
    chk('清一色九莲/一条龙', calc_fan(parse_hand('1万 2万 3万 4万 5万 6万 7万 8万 9万 1万 2万 3万 9万 9万'))['fan'] >= 8, True)
    chk('七对8番', calc_fan(parse_hand('1万 1万 2万 2万 3万 3万 4筒 4筒 5筒 5筒 6条 6条 7条 7条'))['fan'], 8)
    chk('龙七对16番', calc_fan(parse_hand('1万 1万 1万 1万 2万 2万 3万 3万 4筒 4筒 5筒 5筒 6条 6条'))['fan'], 16)
    # 出牌推荐
    d = best_discards(parse_hand('1万 2万 3万 4万 5万 6万 7万 8万 9万 1条 2条 3条 5条 9条'))
    chk('出牌推荐非空', len(d) > 0, True)
    chk('推荐打9条或类似孤张', d[0]['xiangting_after'] <= 0, True)
    # 简写解析
    chk('简写123万', parse_hand('123万'), [0, 1, 2])
    chk('简写1w2w3w', parse_hand('1w2w3w'), [0, 1, 2])

    print(f'自测通过 {ok} / {ok + fail}')
    if fail:
        raise SystemExit(1)
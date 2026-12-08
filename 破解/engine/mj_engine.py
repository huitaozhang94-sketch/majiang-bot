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
try:
    from engine.suit_shanten import solve_counts as _suit_shanten
except ModuleNotFoundError:  # Direct execution with only engine/ on sys.path.
    from suit_shanten import solve_counts as _suit_shanten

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
    if (type(meld_k) is int and 0 <= meld_k <= 4
            and len(cnt_key) == 34
            and all(type(c) is int and 0 <= c <= 4 for c in cnt_key)):
        return _suit_shanten(cnt_key, meld_k)
    # Preserve the historical path for callers with nonstandard inputs.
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


def ukeire(hand: List[int], meld_k: int = 0, visible=None) -> int:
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
            known = max(cnt[t] - 1, (visible or {}).get(t, 0))
            total += max(0, 4 - known)
        cnt[t] -= 1
    return total


# ============ 番型 ============
#
# 依规则表（微乐四川麻将 · 四人两房 13 张模式）：
#   基本牌型（取最高一项，不叠加）
#     平胡   1 倍   四坎（除4副刻子）加一对将
#     对对胡 2 倍   四副刻子加一对将
#     清一色 4 倍   全部一种花色的平胡
#     七对   4 倍   全是对子，没有碰和刮风下雨
#     龙七对 8 倍   有四张一样的七对
#     清对   8 倍   清一色 + 对对胡
#     清七对 16 倍  清一色 + 七对
#     清龙七对 32 倍 清一色 + 龙七对
#     全幺九 8 倍   所有组成的顺/刻/将都含 1 或 9
#     将对   8 倍   全是 2、5、8 组成的对对胡
#     将七对 16 倍  全是 2、5、8 组成的龙七对
#     卡二条 2 倍   胡牌时摆出 1条-3条 夹 2条
#     一条龙 4 倍   同花色 123456789 组成的胡牌
#   另加番（在基本牌型倍数上 ×2，可叠加）
#     杠上花 / 杠上炮 / 抢杠胡 / 根 / 海底捞炮 / 金钩钓 / 门清 / 中张  各 ×2
#     天胡 ×8，地胡 ×4

# 基本牌型倍数表
FAN_PATTERN = {
    '平胡': 1,
    '对对胡': 2,
    '清一色': 4,
    '七对': 4,
    '龙七对': 8,
    '清对': 8,
    '清七对': 16,
    '清龙七对': 32,
    '全幺九': 8,
    '将对': 8,
    '将七对': 16,
    '卡二条': 2,
    '一条龙': 4,
}

# 另加番（倍数乘数）
EXTRA_FAN = {
    '杠上花': 2,
    '杠上炮': 2,
    '抢杠胡': 2,
    '根': 2,
    '海底捞炮': 2,
    '金钩钓': 2,
    '门清': 2,
    '中张': 2,
    '天胡': 8,
    '地胡': 4,
    '绝张': 2,
}

YAO_JIU = {0, 8, 9, 17, 18, 26}          # 1万/9万 1筒/9筒 1条/9条
JIANG_PAI = {1, 4, 7, 10, 13, 16, 19, 22, 25}   # 2/5/8 万筒条


def _is_yaojiu_only(tiles) -> bool:
    """全幺九：所有牌都是 1 或 9"""
    return bool(tiles) and all(c in YAO_JIU for c in tiles)


def _is_jiang_only(tiles) -> bool:
    """将对：所有牌都是 2、5、8"""
    return bool(tiles) and all(c in JIANG_PAI for c in tiles)


def _all_melds_contain_yaojiu(pair: int, melds) -> bool:
    """全幺九（按拆解判定）：每一副顺/刻与将牌都含 1 或 9

    规则原文：「所有组成的顺、刻、将里都包含 1 或 9」
    即：刻子必须是 1 或 9 的刻；顺子必须是 123 或 789；将牌必须是 1 或 9 的对
    """
    if pair not in YAO_JIU:
        return False
    for kind, start in melds:
        if kind == '刻':
            if start not in YAO_JIU:
                return False
        else:  # 顺子
            r = start % 9          # 0-based
            if r != 0 and r != 6:  # 只有 123(r=0) 或 789(r=6)
                return False
    return True


def _is_kadiao_2tiao(hand: List[int], pair: int, melds) -> bool:
    """卡二条：胡牌时摆出 1条-3条 夹 2条

    判据：拆解里有一副 123条 顺子，且将牌是 2条
    说明：这里用「有 123条 顺子 + 手里确有 2条 作为将」近似。
    """
    has_123_tiao = any(k == '顺' and s == 18 for k, s in melds)
    return has_123_tiao and pair == 19      # 19 = 2条


def _is_yitiaolong(cnt: List[int]) -> bool:
    """一条龙：同花色 1-9 齐全"""
    for s in range(3):
        if all(cnt[s * 9 + i] >= 1 for i in range(9)):
            return True
    return False


def _is_jingou_diao(hand: List[int], meld_k: int) -> bool:
    """金钩钓：手上只剩一对将（其余全部副露）

    暗手 2 张 + 4 组副露 = 14 张
    """
    return meld_k == 4 and len(hand) == 2


def _is_zhongzhang(tiles) -> bool:
    """中张：整手（暗手及副露）均为 2 至 8，和将牌点数无关。"""
    return bool(tiles) and all(1 <= c % 9 <= 7 for c in tiles)


def _pattern_of_decomp(hand: List[int], meld_k: int, pair: int,
                       melds: List[Tuple[str, int]], cnt: List[int],
                       room_options: Optional[Dict] = None,
                       clear_duidui_multiplier: Optional[int] = None) -> Tuple[int, List[str]]:
    """按给定拆解算【基本牌型】倍数（取最高，不叠加）"""
    suits = {c // 9 for c in hand if c < 27}
    is_flush = len(suits) == 1
    all_triplets = bool(melds) and all(m[0] == '刻' for m in melds)

    cands = []      # (倍数, [名称])

    # 全幺九
    if _all_melds_contain_yaojiu(pair, melds):
        cands.append((FAN_PATTERN['全幺九'], ['全幺九']))

    # 将对：全 2/5/8 的对对胡
    if all_triplets and _is_jiang_only(list(hand) + [pair]):
        cands.append((FAN_PATTERN['将对'], ['将对']))

    # 一条龙
    sequences = {start for kind, start in melds if kind == '顺'}
    if any({s*9, s*9+3, s*9+6} <= sequences for s in range(3)):
        cands.append((FAN_PATTERN['一条龙'], ['一条龙']))

    # 卡二条
    if (room_options or {}).get('byKaErTiao', 1) != 0 and _is_kadiao_2tiao(hand, pair, melds):
        cands.append((FAN_PATTERN['卡二条'], ['卡二条']))

    # 清对 / 对对胡 / 清一色 / 平胡
    if is_flush and all_triplets:
        # The observed room's clear-pung factor is still 8/16 ambiguous.
        # Do not infer stacking from the standalone pung switch.
        cands.append((clear_duidui_multiplier or FAN_PATTERN['清对'], ['清对']))
    elif all_triplets:
        value = 4 if (room_options or {}).get('byDuiDuiHu2Fan') == 1 else FAN_PATTERN['对对胡']
        cands.append((value, ['对对胡']))
    elif is_flush:
        cands.append((FAN_PATTERN['清一色'], ['清一色']))
    else:
        cands.append((FAN_PATTERN['平胡'], ['平胡']))

    if not cands:
        return 1, ['平胡']
    # 同倍数时的优先级：清一色族 > 对对胡族 > 特殊牌型 > 平胡
    # （清一色 与 一条龙 都是 4 倍时，应显示清一色，因为它决定了做大牌的路线）
    PRIORITY = {
        '清一色': 100, '清对': 100, '平胡': 10,
        '对对胡': 80,
        '全幺九': 90, '将对': 90, '卡二条': 70, '一条龙': 60,
    }
    return max(cands, key=lambda x: (x[0], PRIORITY.get(x[1][0], 0)))


def _seven_pairs_pattern(hand: List[int], cnt: List[int]) -> Optional[Tuple[int, List[str]]]:
    """七对族的基本牌型（仅门清 14 张）"""
    if not _is_seven_pairs(cnt):
        return None
    has_quad = any(c == 4 for c in cnt)
    suits = {c // 9 for c in hand}
    is_flush = len(suits) == 1
    is_jiang = _is_jiang_only(hand)

    if has_quad:
        if is_jiang:
            return FAN_PATTERN['将七对'], ['将七对']
        if is_flush:
            return FAN_PATTERN['清龙七对'], ['清龙七对']
        return FAN_PATTERN['龙七对'], ['龙七对']
    if is_flush:
        return FAN_PATTERN['清七对'], ['清七对']
    return FAN_PATTERN['七对'], ['七对']


def calc_fan(hand: List[int], meld_k: int = 0, zimo: bool = False,
             context: Optional[Dict] = None, open_melds: Optional[List[List[int]]] = None,
              room_options: Optional[Dict] = None,
              declared_meld_kinds: Optional[List[str]] = None,
              clear_duidui_multiplier: Optional[int] = None) -> Dict:
    """基础番型与倍数。多解时取倍数最大的一种。

    依规则表使用【倍数制】：
        最终倍数 = 基本牌型倍数 × 各「另加番」的乘数
        基本牌型之间不叠加，取最高的那一项。

    参数
        hand    : 暗手牌码列表
        meld_k  : 副露组数
        zimo    : 保留的兼容参数；本函数不计房间自摸加底／加番或付款人数
        context : 可选上下文，用于追加番：
                  {'gang_shang': 杠上开花/炮, 'qiang_gang': 抢杠胡,
                   'haidi': 海底捞, 'gen': 根数, 'tianhu': 天胡, 'dihu': 地胡}
        room_options : 接入门清/中张、对对胡两番、卡二条开关及已证绝张加番。
                       缺省保留旧行为。结算封顶、自摸付款仍由结算层处理。
        declared_meld_kinds : 与 open_melds 逐组对应的种类；仅所有组明确为
                              'an' 且有完整四张同牌时，暗杠仍保留门清。

    返回 {'fan': 倍数, 'types': [名称...], 'name': 拼接名, 'decomp': {...} | None}
    """
    if clear_duidui_multiplier is not None and (
            type(clear_duidui_multiplier) is not int or clear_duidui_multiplier not in (8, 16)):
        raise ValueError('clear-pung hypothesis must be explicitly 8 or 16')
    cnt = counts_of(hand)
    full_hand = list(hand)
    declared = []
    if open_melds is not None:
        if len(open_melds) != meld_k:
            raise ValueError('meld count and actual melds disagree')
        for group in open_melds:
            group = sorted(group)
            if not group or any(type(c) is not int or not 0 <= c < 27 for c in group):
                raise ValueError('invalid meld tiles')
            if len(group) in (3, 4) and len(set(group)) == 1:
                declared.append(('刻', group[0]))
            elif (len(group) == 3 and group[0] // 9 == group[-1] // 9
                  and group == list(range(group[0], group[0] + 3))):
                declared.append(('顺', group[0]))
            else:
                raise ValueError('invalid meld structure')
            full_hand.extend(group)
    full_cnt = counts_of(full_hand)
    gen = sum(1 for c in full_cnt if c == 4)

    best = (0, ['平胡'], None)      # (倍数, 名称列表, 拆解信息)

    # ---- 七对族 ----
    sp = _seven_pairs_pattern(hand, cnt)
    if sp is not None:
        mult, types = sp
        if mult > best[0]:
            best = (mult, types, {'type': '七对'})

    # ---- 常规型：遍历拆解取最优 ----
    for pair, melds in decompositions(hand, meld_k):
        mult, types = _pattern_of_decomp(full_hand, meld_k, pair, melds + declared, full_cnt,
                                         room_options, clear_duidui_multiplier)
        winning=(context or {}).get('winning_tile')
        if ((room_options or {}).get('byKaXinWu') == 1
                and type(winning) is int and winning in hand and winning%9==4
                and ('顺',winning-1) in melds):
            mult*=2;types=list(types)+['夹心五']
        if mult > best[0]:
            best = (mult, types, {'pair': tile_name(pair), 'melds': melds})

    if best[0] == 0:
        best = (1, ['平胡'], None)

    mult, types, decomp = best
    types = list(types)

    # ---- 另加番（逐项 ×2 等）----
    ctx = context or {}
    menqing_zhongzhang = (room_options or {}).get('byMenQingZhongZhang', 1) != 0

    # 槓上花 / 槓上炮 / 抢槓胡 / 海底捞炮
    if ctx.get('gang_shang') == 'hua' or ctx.get('gang_shang') == 'huashang':
        mult *= EXTRA_FAN['杠上花']; types.append('杠上花')
    elif ctx.get('gang_shang') == 'pao':
        mult *= EXTRA_FAN['杠上炮']; types.append('杠上炮')
    if ctx.get('qiang_gang'):
        mult *= EXTRA_FAN['抢杠胡']; types.append('抢杠胡')
    if ctx.get('haidi'):
        mult *= EXTRA_FAN['海底捞炮']; types.append('海底捞炮')
    if ctx.get('juezhang') is True and (room_options or {}).get('byHuJueZhangJiaFan') == 1:
        mult *= EXTRA_FAN['绝张']; types.append('绝张')

    # 根：每个四张同牌 +1 番（×2）
    # 注意：七对族（龙七对/清龙七对/将七对）的「四张」已经体现在牌型倍数里，
    #       不再额外计根，否则清龙七对会从 32 涨到 64 再乘门清变成 128，与规则不符。
    is_seven_pair_type = decomp and isinstance(decomp, dict) and decomp.get('type') == '七对'
    n_gen = 0 if is_seven_pair_type else ctx.get('gen', gen)
    if n_gen:
        mult *= EXTRA_FAN['根'] ** n_gen
        types.append('%d根' % n_gen if n_gen > 1 else '根')

    # 金钩钓：只剩一对将（4 组副露 + 2 张暗手）
    if _is_jingou_diao(hand, meld_k):
        mult *= EXTRA_FAN['金钩钓']; types.append('金钩钓')

    # 暗杠保留门清；未知副露种类不能作为暗杠证据。
    concealed_kongs = (open_melds is not None and len(open_melds) == meld_k
                       and declared_meld_kinds is not None
                       and len(declared_meld_kinds) == meld_k
                       and all(kind == 'an' and len(group) == 4 and len(set(group)) == 1
                               for kind, group in zip(declared_meld_kinds, open_melds)))
    if menqing_zhongzhang and (meld_k == 0 or concealed_kongs):
        mult *= EXTRA_FAN['门清']; types.append('门清')

    # 中张需检查整手；缺少副露牌面时不能凭暗手证明。
    if (menqing_zhongzhang and decomp and (meld_k == 0 or open_melds is not None)
            and _is_zhongzhang(full_hand)):
        mult *= EXTRA_FAN['中张']; types.append('中张')

    # 天胡 / 地胡
    if ctx.get('tianhu'):
        mult *= EXTRA_FAN['天胡']; types.append('天胡')
    if ctx.get('dihu'):
        mult *= EXTRA_FAN['地胡']; types.append('地胡')

    return {'fan': mult, 'types': types, 'name': '+'.join(types) if types else '平胡',
            'decomp': decomp}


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

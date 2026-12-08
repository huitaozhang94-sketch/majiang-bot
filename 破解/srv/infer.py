#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
川麻对手手牌推断

输入：state（客户端 decide_state 的 state 字段）
输出：每家一副画像 SeatProfile

推断依据（可靠性从高到低）：

  1. 定缺       定缺门不能作为和牌。仅凭弃牌历史无法确定当前缺门是否清完。

  2. 副露       已确定的面子，花色分布是明牌。同花副露是清一色倾向，非证明。

  3. 牌河       具体打出的那张已公开；相同牌型的其他张仍可能在暗手。
                出牌顺序只提供弱线索，不证明当前搭子或听牌状态。

  4. 可见牌     统计剩余张数；自己打出的牌仍可能补成对手顺子。

  5. 剩余牌墙   巡目越深，越接近听牌。

核心输出：

  lack_cleared   缺门清完了没（None = 不知道）
  can_hu         他能不能胡（= lack_cleared）
  main_suit      他在做哪门（清一色倾向）
  tenpai_prob    兼容字段名；未经实战校准的相对听牌威胁评分 0~1
  waits          他可能要的牌 [(code, weight), ...]
  deal_in_risk   打某张牌的相对点炮风险分值
"""

SUIT_CN = ("万", "筒", "条")

# 起手 13 张，某门的期望张数
EXPECT_PER_SUIT = 13.0 / 3.0


# ---------------------------------------------------------------- 基础解析

from tile_state import tile_code as _code, visible_counts


def _name(c):
    return "%d%s" % (c % 9 + 1, SUIT_CN[c // 9])


def _sequence_companions(code):
    suit, rank = code // 9, code % 9 + 1
    for start in range(max(1, rank - 2), min(7, rank) + 1):
        codes = [suit * 9 + r - 1 for r in range(start, start + 3)]
        yield start, [c for c in codes if c != code]


def _four_complete_melds(melds):
    """Only verified public groups can prove two concealed tiles impossible."""
    if len(melds) != 4:
        return False
    for meld in melds:
        tiles = meld.get('tiles') or []
        kind = str(meld.get('type') or '').lower()
        if (len(tiles) == 3 and len(set(tiles)) == 1
                and kind in ('peng', 'pong', '碰')):
            continue
        if (len(tiles) == 4 and len(set(tiles)) == 1
                and kind in ('gang', 'kong', 'angang', 'minggang', 'bugang',
                             'an_gang', 'ming_gang', 'bu_gang', '杠')):
            continue
        if (len(tiles) == 3 and kind in ('chi', '吃') and len(set(tiles)) == 3
                and len({c // 9 for c in tiles}) == 1
                and sorted(tiles) == list(range(min(tiles), min(tiles) + 3))):
            continue
        return False
    return True


def _candidate_inventory_factor(code, visible, sequence_allowed=True):
    # This candidate represents our own physical discard, not another draw
    # from unseen inventory. Only its OTHER sequence companions must remain
    # unseen. With no such sequence, retain the old nonzero pair-risk factor.
    if sequence_allowed and any(all(visible.get(c, 0) < 4 for c in companions)
           for _, companions in _sequence_companions(code)):
        return 1.0
    unseen = max(0, 4 - visible.get(code, 0))
    return max(0.25, min(unseen, 4) / 4.0)


def _rivers(state):
    """{seat: [code, ...]}  按出牌顺序"""
    out = {}
    d = state.get("discards") or {}
    if not isinstance(d, dict):
        return out
    for k, tiles in d.items():
        try:
            seat = int(k)
        except (TypeError, ValueError):
            continue
        lst = []
        for t in (tiles or []):
            c = _code(t)
            if c is not None:
                lst.append(c)
        out[seat] = lst
    return out


def _melds(state):
    """{seat: [{"type":str, "tiles":[code,...]}, ...]}"""
    out = {}

    def _parse(seat, arr):
        lst = []
        for m in (arr or []):
            if not isinstance(m, dict):
                continue
            codes = []
            for t in (m.get("tiles") or []):
                c = _code(t)
                if c is not None:
                    codes.append(c)
            lst.append({"type": str(m.get("type") or ""), "tiles": codes})
        out[seat] = lst

    om = state.get("opponent_melds") or {}
    if isinstance(om, dict):
        for k, arr in om.items():
            try:
                seat = int(k)
            except (TypeError, ValueError):
                continue
            _parse(seat, arr)

    mi = state.get("my_index")
    if isinstance(mi, int):
        _parse(mi, state.get("melds") or [])
    return out


def _dingque(state):
    """{seat: 0/1/2}"""
    out = {}
    ds = state.get("dingque_suits")
    if isinstance(ds, dict):
        for k, v in ds.items():
            try:
                seat = int(k)
            except (TypeError, ValueError):
                continue
            if isinstance(v, int) and 0 <= v <= 2:
                out[seat] = v
    mi = state.get("my_index")
    dq = state.get("dingque_suit")
    if isinstance(mi, int) and isinstance(dq, int) and 0 <= dq <= 2:
        out.setdefault(mi, dq)
    return out



def _turn(state):
    """巡目。开局牌墙 55 张，每巡消耗 4 张。

    实测日志：开局 remaining=55 → 第 1 巡。
              remaining=23 → 第 9 巡。吻合。
    """
    remain = state.get("remaining_tiles")
    if not isinstance(remain, int):
        # 没给就按牌河长度估
        total_river = sum(len(v) for v in _rivers(state).values())
        return max(1, int(total_river / 4) + 1)
    return max(1, int((56 - remain) / 4.0) + 1)


# ---------------------------------------------------------------- 缺门推断

def _lack_state(seat, dq, river, turn, n_melds, n_hand=None):
    """Discard history cannot establish whether the current hand lacks a suit.

    Even a recent lack-suit discard could be the last one. Unknown must not
    suppress an opponent's threat. Exact hand observations can be added later.
    """
    return None


def _main_suit_suspect(seat, river, melds, dq, vis, n_melds):
    """他在做哪门（清一色倾向）。返回 (suit, 置信度) 或 (None, 0)

    三条线索：

      A. 副露花色集中：同花副露越多，清一色倾向越强，暗手仍可能有其他花色
      B. 牌河花色分布：某门打得极少 = 他在留这门
      C. 定缺排除：缺门不可能是主花色
    """
    # Public meld tiles and the declared lack suit are hard constraints on a flush.
    # Check every tile before either heuristic; a majority cannot overrule a conflict.
    exposed_suits = {c // 9 for m in melds for c in m["tiles"]}
    allowed_suits = {s for s in (0, 1, 2)
                     if s != dq and exposed_suits <= {s}}
    if not allowed_suits:
        return None, 0.0

    # A. 副露集中度（倾向，不能证明剩余暗手也同花）
    if melds:
        per = {0: 0, 1: 0, 2: 0}
        for m in melds:
            if m["tiles"]:
                per[m["tiles"][0] // 9] += 1
        total = sum(per.values())
        if total >= 2:
            best_s = max(per, key=lambda s: per[s])
            if per[best_s] >= 2 and per[best_s] / total >= 0.66:
                conf = 0.55 if per[best_s] == 2 else 0.85
                return best_s, min(1.0, conf)

    # B. 牌河花色分布
    if len(river) >= 6:
        per_r = {0: 0, 1: 0, 2: 0}
        for c in river:
            per_r[c // 9] += 1
        # 排除定缺门
        cand = [s for s in (0, 1, 2) if s != dq]
        if cand:
            # 打得最少的门 = 最可能在留
            min_s = min(cand, key=lambda s: per_r[s])
            max_s = max(cand, key=lambda s: per_r[s])
            # 差异要明显
            if (min_s in allowed_suits
                    and per_r[max_s] - per_r[min_s] >= 4 and per_r[min_s] <= 2):
                return min_s, 0.45

    return None, 0.0


# ---------------------------------------------------------------- 听牌概率

def _tenpai_prob(n_melds, turn, river, lack_cleared, remaining):
    """听牌概率 0 ~ 1

    硬约束优先：缺门没清完 → 0（他根本不能胡）
    """
    if lack_cleared is False:
        return 0.0

    # 副露越多越接近听牌
    base = {0: 0.02, 1: 0.16, 2: 0.36, 3: 0.56, 4: 0.74}.get(min(n_melds, 4), 0.0)

    # 巡目
    if turn <= 3:
        tb = 0.0
    elif turn <= 6:
        tb = 0.06
    elif turn <= 10:
        tb = 0.16
    elif turn <= 14:
        tb = 0.26
    else:
        tb = 0.36

    # 牌河模式：最近 3 张全是边张(1/9) 或全是现物 → 典型「听牌后打安全牌」
    pattern = 0.0
    if len(river) >= 5:
        last3 = river[-3:]
        all_edge = all(c % 9 in (0, 8) for c in last3)
        if all_edge:
            pattern = 0.10
        # 前半局打中张、后半局打边张 = 明显转折
        first = river[:max(1, len(river) // 2)]
        mid_first = sum(1 for c in first if 2 <= c % 9 <= 6) / max(1, len(first))
        mid_last = sum(1 for c in last3 if 2 <= c % 9 <= 6) / max(1, len(last3))
        if mid_first >= 0.5 and mid_last == 0.0:
            pattern = max(pattern, 0.12)

    v = base + tb + pattern

    if lack_cleared is None:
        v *= 0.85    # 定缺未知，打折

    return max(0.0, min(1.0, v))


# ---------------------------------------------------------------- 要什么牌

def _waits_estimate(seat, river, melds, dq, vis, n_melds, tenpai, main_suit,
                    lack_cleared):
    """他要什么牌 [(code, weight), ...]，按权重降序

    对 27 种牌逐个打分：

      硬排除：定缺门
      弱信号：历史弃牌（不代表当前不需要）
      结构：中张比边张更可能被需要
      花色：主花色加成
      壁牌：相邻已现完 → 顺子搭不成，需求下降
    """
    if tenpai <= 0.01:
        return []

    river_set = set(river)
    out = []
    sequence_allowed = not _four_complete_melds(melds)

    # 七对嫌疑：牌河里某张牌只打过 1 张而没打过第 2 张 → 可能在攒对
    # 简化：他打过的牌类型很少但数量不少 → 说明打的都是孤张
    qidui_suspect = (n_melds == 0 and len(river) >= 8
                     and len(river_set) / max(1, len(river)) >= 0.85)

    for c in range(27):
        s, r = c // 9, c % 9 + 1

        # 缺门 → 不要
        if dq is not None and s == dq:
            continue
        # The tile we discard can complete a sequence even if all copies are visible.

        w = 1.0

        # 他打过这张（现物）→ 大概率不要
        if c in river_set:
            w *= 0.8
            # 七对可能留对子
            if qidui_suspect:
                w *= 1.1
        # Nearby historical discards do not establish the opponent's present
        # concealed tiles; their other copies may still form a sequence.

        # 中张比边张更需要
        dist = abs(r - 5)
        w *= (1.0 + (4 - dist) / 4.0 * 0.5)

        # 主花色加成
        if main_suit is not None and s == main_suit:
            w *= 1.6

        # 副露花色加成
        if melds:
            per = {0: 0, 1: 0, 2: 0}
            for m in melds:
                if m["tiles"]:
                    per[m["tiles"][0] // 9] += 1
            if per.get(s, 0) >= 1:
                w *= (1.0 + per[s] * 0.25)

        w *= _candidate_inventory_factor(c, vis, sequence_allowed=sequence_allowed)

        out.append((c, w))

    if not out:
        return []

    # 归一化到 tenpai_prob
    total = sum(w for _, w in out)
    if total <= 0:
        return []
    return sorted(((c, w / total * tenpai) for c, w in out),
                  key=lambda x: -x[1])


# ---------------------------------------------------------------- 顺子公开库存证据

def _sequence_evidence(hand, river, dq, visible, melds):
    """Potential companions, not opponent ownership or a calibrated chance.

    Candidate is a tile in our hand, already included in visible; it is the
    tile being offered, so never require an additional unseen copy of it.
    """
    candidates = {}
    four_meld_excluded = _four_complete_melds(melds)
    for code in sorted(set(hand)):
        suit, rank = code // 9, code % 9 + 1
        lack_excluded = type(dq) is int and suit == dq
        possible, excluded = [], []
        for start, companions in _sequence_companions(code):
            unseen = [max(0, 4 - visible.get(c, 0)) for c in companions]
            row = {'sequence': '%d-%d-%d%s' % (start, start+1, start+2, SUIT_CN[suit]),
                   'companions': [_name(c) for c in companions], 'unseen': unseen}
            exhausted = [_name(c) for c, count in zip(companions, unseen) if count == 0]
            if exhausted or lack_excluded or four_meld_excluded:
                row['exhausted'] = exhausted
                if four_meld_excluded:
                    row['reason'] = '四组副露时暗手仅余一张，不能持有两张顺子搭子'
                excluded.append(row)
            else:
                possible.append(row)
        candidates[str(code)] = {'tile': _name(code), 'candidate_seen': min(4, visible.get(code, 0)),
                                 'possible': possible, 'excluded': excluded,
                                 'lack_excluded': lack_excluded,
                                 'four_meld_excluded': four_meld_excluded}
    return {'recent_discards': [_name(c) for c in river[-3:]], 'candidates': candidates,
            'basis': '仅按公开未见数排除耗尽搭子；未见牌可能在墙或任何暗手，不能确定对手持有或计算真实概率。'
                     '无可行顺子仍可能对子、单吊或其他牌型；历史出牌不证明现在暗手。'}


# ---------------------------------------------------------------- 单家画像

def seat_profile(state, seat, my_index=None):
    """单家画像"""
    rivers = _rivers(state)
    melds_all = _melds(state)
    dq_map = _dingque(state)
    vis = visible_counts(state, my_index)

    river = rivers.get(seat, [])
    melds = melds_all.get(seat, [])
    dq = dq_map.get(seat)
    n_melds = len(melds)

    turn = _turn(state)
    remain = state.get("remaining_tiles")

    # 手牌张数
    hs = state.get("hand_sizes")
    n_hand = None
    if isinstance(hs, dict):
        v = hs.get(seat, hs.get(str(seat)))
        if isinstance(v, int):
            n_hand = v
    if n_hand is None:
        n_hand = 13 - 3 * n_melds

    lack_cleared = _lack_state(seat, dq, river, turn, n_melds, n_hand)
    main_suit, main_conf = _main_suit_suspect(seat, river, melds, dq, vis, n_melds)
    tenpai = _tenpai_prob(n_melds, turn, river, lack_cleared, remain)
    waits = _waits_estimate(seat, river, melds, dq, vis, n_melds, tenpai,
                            main_suit, lack_cleared)
    from public_feasibility import inventory_evidence, ron_structure
    evidence = inventory_evidence(state, my_index)
    structures = {str(c): ron_structure(state, seat, c, my_index, evidence)
                  for c in sorted(evidence['own_hand']) if c is not None}
    waits = [(c, weight) for c, weight in waits
             if (structures.get(str(c)) or {}).get('can_ron') is not False]
    own_hand = [_code(t) for t in state.get('hand') or []]
    sequences = _sequence_evidence([c for c in own_hand if c is not None], river, dq, vis, melds)

    # Only the declared lack suit is ruled out by game rules.
    safe = {c for c in range(27) if dq is not None and c // 9 == dq}

    notes = []
    if dq is not None:
        notes.append("缺%s" % SUIT_CN[dq])
    if lack_cleared is True:
        notes.append("缺门已清(可胡)")
    elif lack_cleared is False:
        notes.append("缺门未清(不能胡)")
    if n_melds:
        notes.append("副露%d组" % n_melds)
    if main_suit is not None and main_conf >= 0.4:
        notes.append("疑做%s清一色，线索评分%.2f" % (SUIT_CN[main_suit], main_conf))
    if tenpai >= 0.5:
        notes.append("听牌威胁评分%.2f（未经实战校准）" % tenpai)

    return {
        "seat": seat,
        "dingque": dq,
        "n_melds": n_melds,
        "n_hand": n_hand,
        "river": river,
        "turn": turn,
        "lack_cleared": lack_cleared,
        "can_hu": bool(lack_cleared) if lack_cleared is not None else None,
        "main_suit": main_suit,
        "main_conf": round(main_conf, 2),
        "tenpai_prob": round(tenpai, 2),
        "waits": [(c, round(w, 4)) for c, w in waits],
        "safe_tiles": sorted(safe),
        "ron_structures": structures,
        "notes": notes,
        "sequence_evidence": sequences,
    }


def infer_all(state, my_index=None):
    """全部对手画像 {seat: profile}，排除我自己和已胡的人"""
    if not isinstance(my_index, int):
        my_index = state.get("my_index")
    if not isinstance(my_index, int):
        my_index = 0

    # Use the same four-seat/explicit-winner contract as danger_table.
    # Partial decoder presence must not erase risk or the UI opponent profile.
    from defense import alive_opponents
    out = {}
    for seat in alive_opponents(state, my_index):
        out[seat] = seat_profile(state, seat, my_index)
    return out


# ---------------------------------------------------------------- 点炮概率

def deal_in_risk(state, my_index, candidates=None):
    """打某张牌的相对点炮风险分值 {code: 0~1}

    算法：对每个对手，用他的 tenpai_prob × 该牌在他的 waits 里的权重。
    取所有对手的最大值（点一个人就够赔了）。
    """
    profiles = infer_all(state, my_index)
    if not profiles:
        return {c: 0.0 for c in (candidates or range(27))}

    if candidates is None:
        candidates = range(27)

    out = {}
    for c in candidates:
        worst = 0.0
        for p in profiles.values():
            w = dict(p["waits"]).get(c, 0.0)
            if w > worst:
                worst = w
        out[c] = min(1.0, worst)
    return out


def threat_summary(state, my_index):
    """全局威胁摘要，给 UI 用"""
    profiles = infer_all(state, my_index)
    alive = [p for p in profiles.values() if p["can_hu"] is not False]
    most = max(profiles.values(), key=lambda p: p["tenpai_prob"]) if profiles else None

    parts = []
    for seat, p in sorted(profiles.items()):
        if p["can_hu"] is False:
            parts.append("P%d缺门未清(不能胡)" % seat)
        elif p["tenpai_prob"] >= 0.5:
            w = p["waits"][:2]
            wtxt = "/".join(_name(c) for c, _ in w) if w else "?"
            parts.append("P%d听牌威胁评分%.2f，可能需要%s" % (seat, p["tenpai_prob"], wtxt))

    return {
        "n_alive_can_hu": len(alive),
        "max_tenpai": round(most["tenpai_prob"], 2) if most else 0.0,
        "summary": " | ".join(parts) if parts else "无明显威胁",
        "profiles": {
            seat: {
                "dingque": (SUIT_CN[p["dingque"]] if p["dingque"] is not None else None),
                "can_hu": p["can_hu"],
                "tenpai": p["tenpai_prob"],
                "main_suit": (SUIT_CN[p["main_suit"]] if p["main_suit"] is not None else None),
                "waits": [_name(c) for c, _ in p["waits"][:3]],
                "notes": p["notes"],
                "sequence_evidence": p["sequence_evidence"],
                "ron_structures": p["ron_structures"],
            }
            for seat, p in profiles.items()
        },
    }


# ---------------------------------------------------------------- 自测

if __name__ == "__main__":
    # 用第 3 局的真实数据验证
    demo = {
        "hand": [{"suit": 1, "rank": r} for r in (3, 4, 5, 7, 8, 9)] +
                [{"suit": 2, "rank": r} for r in (3, 7)],
        "melds": [{"type": "peng", "tiles": [{"suit": 1, "rank": 4}] * 3}],
        "my_index": 0,
        "hand_sizes": {0: 8, 1: 7, 2: 7, 3: 10},
        "dingque_suit": 0,
        "dingque_suits": {"0": 0, "1": 2, "2": 0, "3": 0},
        "remaining_tiles": 23,
        "discards": {
            "0": [{"suit": 0, "rank": 7}, {"suit": 1, "rank": 9},
                  {"suit": 2, "rank": 5}, {"suit": 1, "rank": 5},
                  {"suit": 0, "rank": 4}, {"suit": 1, "rank": 3}],
            "1": [{"suit": 1, "rank": 1}, {"suit": 1, "rank": 8},
                  {"suit": 1, "rank": 9}, {"suit": 2, "rank": 6},
                  {"suit": 2, "rank": 9}, {"suit": 1, "rank": 6},
                  {"suit": 0, "rank": 1}, {"suit": 0, "rank": 3}],
            "2": [{"suit": 0, "rank": 7}, {"suit": 0, "rank": 2},
                  {"suit": 0, "rank": 2}, {"suit": 1, "rank": 8},
                  {"suit": 0, "rank": 9}, {"suit": 0, "rank": 3}],
            "3": [{"suit": 1, "rank": 8}, {"suit": 2, "rank": 2},
                  {"suit": 0, "rank": 4}, {"suit": 1, "rank": 3},
                  {"suit": 0, "rank": 3}, {"suit": 2, "rank": 5}],
        },
        "opponent_melds": {
            "1": [{"type": "gang", "tiles": [{"suit": 0, "rank": 1}] * 4},
                  {"type": "peng", "tiles": [{"suit": 0, "rank": 8}] * 3}],
            "2": [{"type": "gang", "tiles": [{"suit": 2, "rank": 9}] * 4},
                  {"type": "peng", "tiles": [{"suit": 1, "rank": 2}] * 3}],
            "3": [{"type": "gang", "tiles": [{"suit": 2, "rank": 8}] * 4},
                  {"type": "peng", "tiles": [{"suit": 2, "rank": 1}] * 3}],
        },
    }

    print("=== 第3局 21:23:12 对手画像 ===\n")
    profs = infer_all(demo, 0)
    for seat, p in sorted(profs.items()):
        print("P%d: 缺%s 副露%d组 手牌%d张 巡目%d"
              % (seat,
                 SUIT_CN[p["dingque"]] if p["dingque"] is not None else "?",
                 p["n_melds"], p["n_hand"], p["turn"]))
        print("    缺门清完: %s   可胡: %s" % (p["lack_cleared"], p["can_hu"]))
        print("    听牌概率: %.0f%%" % (p["tenpai_prob"] * 100))
        if p["waits"]:
            print("    可能要: %s" % " ".join(
                "%s(%.2f)" % (_name(c), w) for c, w in p["waits"][:5]))
        print("    %s" % " / ".join(p["notes"]))
        print()

    print("=== 威胁摘要 ===")
    ts = threat_summary(demo, 0)
    print(ts["summary"])
    print()

    print("=== 我手牌每张的点炮概率 ===")
    hand = [_code(t) for t in demo["hand"]]
    risk = deal_in_risk(demo, 0, candidates=sorted(set(hand)))
    for c in sorted(set(hand), key=lambda x: -risk[x]):
        print("  %-4s %.3f  %s" % (_name(c), risk[c],
              "← 危险!" if risk[c] > 0.15 else ("← 安全" if risk[c] < 0.03 else "")))

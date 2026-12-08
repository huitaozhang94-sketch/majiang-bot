"""Exact shanten from immutable, cached suit frontiers.

For each (meld count, head count), extra taatsu can be left unused, so
retaining the maximum taatsu count is sufficient. No hand is mutated.
"""
from functools import lru_cache


@lru_cache(maxsize=100000)
def _options(counts, numbered):
    pos = next((i for i, c in enumerate(counts) if c), None)
    if pos is None:
        return ((0, 0, 0),)
    choices = [((pos,), 0, 0, 0)]
    if counts[pos] >= 3:
        choices.append(((pos, pos, pos), 1, 0, 0))
    if counts[pos] >= 2:
        choices.extend([((pos, pos), 0, 1, 0), ((pos, pos), 0, 0, 1)])
    if numbered:
        if pos <= 6 and counts[pos + 1] and counts[pos + 2]:
            choices.append(((pos, pos + 1, pos + 2), 1, 0, 0))
        if pos <= 7 and counts[pos + 1]:
            choices.append(((pos, pos + 1), 0, 1, 0))
        if pos <= 6 and counts[pos + 2]:
            choices.append(((pos, pos + 2), 0, 1, 0))
    best = {}
    for remove, dm, dt, dh in choices:
        rest = list(counts)
        for i in remove:
            rest[i] -= 1
        for m, t, h in _options(tuple(rest), numbered):
            m += dm
            h += dh
            if m > 4 or h > 1:
                continue
            t = min(t + dt, 4 - m)
            key = (m, h)
            best[key] = max(best.get(key, -1), t)
    return tuple((m, t, h) for (m, h), t in sorted(best.items()))


def solve_counts(counts, meld_k):
    """Solve a 34-count legal hand; caller owns the full-hand cache."""
    limit = 4 - meld_k
    frontier = {(0, 0): 0}
    groups = ((counts[:9], True), (counts[9:18], True),
              (counts[18:27], True), (counts[27:], False))
    for group, numbered in groups:
        joined = {}
        for (m, h), t in frontier.items():
            for gm, gt, gh in _options(tuple(group), numbered):
                nm, nh = m + gm, h + gh
                if nm > limit or nh > 1:
                    continue
                nt = min(t + gt, limit - nm)
                key = (nm, nh)
                joined[key] = max(joined.get(key, -1), nt)
        frontier = joined
    normal = 8 - max(2 * (meld_k + m) + t + h
                     for (m, h), t in frontier.items())
    if meld_k == 0 and sum(counts) in (13, 14):
        normal = min(normal, 6 - sum(c // 2 for c in counts))
    return normal

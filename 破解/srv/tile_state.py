"""Shared wire tile parsing and visible inventory (river mirrors discards)."""
from collections import Counter


def tile_code(tile):
    if not isinstance(tile, dict):
        return None
    suit, rank = tile.get('suit'), tile.get('rank')
    if isinstance(suit, str):
        suit = {'wan': 0, 'tong': 1, 'tiao': 2}.get(suit)
    if type(suit) is int and type(rank) is int and 0 <= suit <= 2 and 1 <= rank <= 9:
        return suit * 9 + rank - 1
    return None


def confirmed_concealed_kong(meld, seat):
    """Prefer explicit kong provenance, then support the legacy self-source format."""
    tiles = [tile_code(tile) for tile in meld.get('tiles') or []]
    if len(tiles) != 4 or None in tiles or len(set(tiles)) != 1:
        return False
    kinds = {str(meld.get(key) or '').lower() for key in ('type', 'kind', 'gang_kind')}
    concealed = meld.get('concealed')
    if concealed is False or kinds & {'peng', 'pong', '碰', 'ming', 'minggang', 'ming_gang', '明杠',
                                      'bu', 'bugang', 'bu_gang', '补杠', '加杠'}:
        return False
    if concealed is True or kinds & {'an', 'angang', 'an_gang', '暗杠'}:
        return True
    source = meld.get('from_who')
    return (str(meld.get('type', '')).lower() == 'gang' and type(seat) is int and seat in range(4)
            and type(source) is int and source == seat)


def _count(tiles):
    return Counter(c for t in (tiles or []) if (c := tile_code(t)) is not None)


def visible_counts(state, my_index=None):
    """river is the unclaimed table river; discards is historical per-seat data.

    Recorded states show claimed tiles removed from river but kept in discards.
    Fall back to historical discards only when river is unavailable, subtracting
    identifiable claimed tiles. Cap inconsistent decoder snapshots at four.
    """
    discards = Counter()
    for tiles in (state.get('discards') or {}).values():
        discards.update(_count(tiles))
    has_river = isinstance(state.get('river'), list)
    public = _count(state['river']) if has_river else discards
    own = state.get('my_index') if my_index is None else my_index
    all_melds = [(own, m) for m in state.get('melds') or []]
    for seat, melds in (state.get('opponent_melds') or {}).items():
        if str(seat) == str(own):
            continue
        for meld in melds or []:
            all_melds.append((seat, meld))
    if not has_river:
        for seat, meld in all_melds:
            source = meld.get('from_who')
            tiles = list(_count(meld.get('tiles')))
            if source is not None and str(source) != str(seat) and tiles:
                source_river = (state.get('discards') or {}).get(str(source),
                                 (state.get('discards') or {}).get(source, []))
                if _count(source_river).get(tiles[0], 0):
                    public[tiles[0]] = max(0, public[tiles[0]] - 1)
    for _, meld in all_melds:
        public.update(_count(meld.get('tiles')))
    public.update(_count(state.get('hand')))
    return {c: min(4, n) for c, n in public.items()}

"""Read-only comparison of the native exchange and the validated pair-preserving alternative."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from live_advice.evening_own_actions import controls_match
from training import exchange_pair_projection as projection, fast_shanten


MODEL = Path(__file__).resolve().parents[1] / 'artifacts/exchange-pair-20261119/receipt-bank.json'
MODEL_SHA = '6ffba75cdce2753aec0b5909d92bfa57f4d77392739e10144b448abc37f4d899'
POLICY_SHA = '2bc78ded3dcc5c8d1112369edd5010c1009284c63109bfbdb740b067f9f85142'
SHANTEN_SHA = '4afdd448394378bf19b01d31759c9ff803fafb54d68ec5ceae0be034a95f649a'
SUITS = ('万', '筒', '条')
CODE = {f'Tile({s},{r})': i*9+r-1 for i,s in enumerate(('wan','tong','tiao')) for r in range(1,10)}


@lru_cache(maxsize=1)
def _bank():
    try:
        raw = MODEL.read_bytes()
        if (sha256(raw).hexdigest() != MODEL_SHA or
                sha256(Path(projection.__file__).read_bytes()).hexdigest() != POLICY_SHA or
                sha256(Path(fast_shanten.__file__).read_bytes()).hexdigest() != SHANTEN_SHA):
            return None
        rows = tuple((tuple(ranks), n) for ranks,n in json.loads(raw)['ranks'])
        if (len(rows) != 130 or len({r for r,n in rows}) != 130 or sum(n for r,n in rows) != 384
                or any(len(r) != 3 or tuple(sorted(r)) != r or type(n) is not int or n <= 0 or
                       any(type(c) is not int or c not in range(9) for c in r) for r,n in rows)):
            return None
        return rows
    except (OSError, KeyError, TypeError, ValueError):
        return None


def available():
    return _bank() is not None


def _hand(body):
    from srv.tile_state import tile_code
    from training.recorded_native_profile import CONTROLS
    if (not isinstance(body, dict) or body.get('available') != ['huanpai'] or
            body.get('coop_huanpai') is not False or not controls_match(body, CONTROLS)):
        return None
    state = body['state']
    if (state.get('game_over') or state.get('river') or state.get('melds') or state.get('won_players') or
            any((state.get('opponent_melds') or {}).values()) or any((state.get('discards') or {}).values()) or
            state.get('dingque_suit') in (0, 1, 2) or type(state.get('my_index')) is not int or
            state['my_index'] not in range(4) or not isinstance(state.get('hand'), list) or
            len(state['hand']) not in (13, 14)):
        return None
    if any(type(s) is int and s in range(3) for s in (state.get('dingque_suits') or {}).values()):
        return None
    hand = [tile_code(t) for t in state['hand']]
    if None in hand or max(Counter(hand).values()) > 4:
        return None
    return tuple(sorted(hand))


def _display(code):
    return f'{code%9+1}{SUITS[code//9]}'


@lru_cache(maxsize=128)
def _project(hand, original):
    # Cache immutable values only. Separate requests each receive a new JSON tree.
    candidate, detail = projection.choose(hand, original, _bank())
    if not detail['changed']:
        return None
    return tuple(candidate), float(detail['expected_distance_change'])


def _compare(hand, response):
    raw = response.get('huanpai_tiles')
    if (response.get('action_type') != 'huanpai' or not isinstance(raw, list) or len(raw) != 3 or
            any(v not in CODE for v in raw) or (response.get('tile_label') and response['tile_label'] not in raw)):
        return None
    original = tuple(sorted(CODE[t] for t in raw))
    held = Counter(hand)
    if len({v//9 for v in original}) != 1 or Counter(original)-held or not available():
        return None
    result = _project(hand, original)
    if result is None:
        return None
    other, distance = result
    if len(other) != 3 or len({v//9 for v in other}) != 1 or Counter(other)-held or other==original:
        return None
    base_left, new_left = held-Counter(original), held-Counter(other)
    preserved = []
    for c in sorted(new_left):
        if new_left[c]//2 > base_left[c]//2 or new_left[c]>=3>base_left[c]:
            group = {2:'对子',3:'刻子',4:'四张'}[new_left[c]]
            preserved.append(_display(c)+group)
    if not preserved:
        return None
    base_labels, alternative = list(map(_display,original)), list(map(_display,other))
    text = (f'原方案送{"、".join(base_labels)}。保对备选送{"、".join(alternative)}，'
            f'留下{"、".join(preserved)}。')
    if abs(distance) > 1e-6:
        direction = '多' if distance > 0 else '少'
        text += f'按24种模拟换入比较，备选平均需{direction}进{abs(distance):.2f}张才能成牌。'
    text += '1024副独立模拟中有89手改换，整批折算每29手比原换法少6.68分。自动换牌沿用原方案。'
    return dict(mode='display_only', execution_authorized=False, native_tiles=base_labels,
                alternative_tiles=alternative, preserved_groups=preserved,
                estimated_extra_acquisitions=distance, display_text=text)


def exchange_preview(body):
    """Return public text data for a manual viewer; no native action or execution callback."""
    try:
        hand = _hand(body)
        if hand is None:
            return None
        from decider import decide_huanpai
        return _compare(hand, decide_huanpai(list(hand), {'my_index':body['state']['my_index']}))
    except (ArithmeticError, AttributeError, ImportError, KeyError, TypeError, ValueError):
        return None


def review(body, response):
    """Attach a comparison to a normal exchange response with its original executable fields."""
    try:
        if not isinstance(response, dict) or response.get('action_type') != 'huanpai':
            return response
        hand = _hand(body)
        note = _compare(hand, response) if hand is not None else None
        if note is None:
            return response
        analysis = response.get('analysis') or {}
        old = str(analysis.get('explanation') or '')
        text = note['display_text']
        if not old.startswith(text):
            old = '\n'.join(filter(None, (text, old)))
        return dict(response, analysis=dict(analysis, exchange_pair_preview=note, explanation=old[:480]))
    except (ArithmeticError, AttributeError, ImportError, KeyError, TypeError, ValueError):
        return response

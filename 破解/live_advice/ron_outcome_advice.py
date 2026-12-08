"""Display validated first-ron scenarios to a human using the frozen simulation model."""
from collections import OrderedDict
from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from threading import RLock

import numpy as np

from live_advice import stock_evidence, study_advice
from live_advice.evening_own_actions import controls_match
from training import ron_outcome_forecast as policy


MODEL = Path(__file__).resolve().parents[1] / 'artifacts/ron-outcomes-20261119/model.json'
MODEL_SHA = '528b2e282068fc677097a99c7325b4464ffdfbfc56f0966689aa7b6aa5b9569c'
SOURCE_SHA = '4497599b7c4f8f80f77d6f17073d6a418adc6ad1fc2157ae0521310ea7e067a5'
STOCK_SHA = 'a029a33102e9ddabe7fcb622a675bc2fc4c82b851ebd6532593c58eb066b8469'
OPENING = {'huanpai', 'dingque', 'dingquewan', 'dingquetong', 'dingquetiao'}
OUTCOMES = ('unwon', 'ron', 'self_draw')


@lru_cache(maxsize=1)
def _model():
    try:
        data = MODEL.read_bytes()
        if (sha256(data).hexdigest() != MODEL_SHA or
                sha256(Path(policy.__file__).read_bytes()).hexdigest() != SOURCE_SHA):
            return None
        model = json.loads(data)
        n = len(policy.FEATURES)
        if model['features'] != list(policy.FEATURES):
            return None
        shapes = [(model['mean'], (n,)), (model['scale'], (n,)),
                  (model['logits'], (n+1, 3)), (model['prior'], (3,)),
                  (model['value']['1'], (n+1,)), (model['value']['2'], (n+1,)),
                  (model['other'], (n+1,))]
        for values, shape in shapes:
            array = np.asarray(values, dtype=float)
            if array.shape != shape or not np.isfinite(array).all():
                return None
        return model if min(model['scale']) > 0 else None
    except (OSError, KeyError, TypeError, ValueError):
        return None


def available():
    return (stock_evidence.MODEL_SHA == STOCK_SHA and
            stock_evidence.coefficients() is not None and _model() is not None)


def _hand_key(body, state):
    scope = (body.get('manual_plan') or {}).get('scope_id')
    device = body.get('device_id')
    room = body.get('room') or state.get('room_number')
    number, seat = state.get('round_number'), state.get('my_index')
    if (not isinstance(scope, str) or not scope.strip() or len(scope) > 128 or
            type(room) not in (int, str) or not str(room).strip() or len(str(room)) > 64 or
            str(room).strip() in ('0', '--') or
            state.get('room_number') and str(state['room_number']) != str(room) or
            type(number) is not int or number < 1 or type(seat) is not int or seat not in range(4)):
        return None
    if 'device_id' in body:
        if not isinstance(device, str) or not device.strip() or len(device) > 256:
            return None
    elif not re.fullmatch('[0-9a-fA-F]{32}', scope) or len(set(scope.lower())) < 6:
        return None
    return (device, scope, str(room), number, seat, bool(body.get('diagnostic')))


def _opening(state, menu, action):
    from tile_state import tile_code
    hand = state.get('hand')
    return (bool(menu) and menu <= OPENING and action in OPENING and
            not state.get('river') and not any((state.get('discards') or {}).values()) and
            not state.get('melds') and not any((state.get('opponent_melds') or {}).values()) and
            not state.get('won_players') and not state.get('game_over') and
            isinstance(hand, list) and len(hand) in (13, 14) and
            all(tile_code(tile) is not None for tile in hand))


def _offer_key(state):
    public = [state.get(k) for k in ('river', 'discards', 'hand', 'melds', 'opponent_melds',
                                     'remaining_tiles', 'won_players')]
    return sha256(json.dumps(public, sort_keys=True, separators=(',', ':')).encode()).digest()


@dataclass
class _Hand:
    opened: bool
    ended: bool = False
    first: bytes | None = None
    # Per opponent, retain when their latest set of kongs first appeared.
    kongs: dict = field(default_factory=dict)


def _update_kongs(hand, state):
    from tile_state import tile_code
    visible = state.get('opponent_melds')
    discards = state.get('discards')
    if not isinstance(visible, dict) or not isinstance(discards, dict):
        return
    for seat in range(4):
        groups = visible.get(str(seat), visible.get(seat, []))
        signature = []
        for meld in groups:
            tiles = meld['tiles']
            if len(tiles) == 4 or 'gang' in str(meld.get('type', '')).lower():
                signature.append(tuple(tile_code(tile) for tile in tiles))
        if not signature:
            hand.kongs.pop(seat, None)
            continue
        signature = tuple(sorted(signature))
        history = tuple(tile_code(t) for t in discards.get(str(seat), discards.get(seat, [])))
        previous = hand.kongs.get(seat)
        if previous is None or previous[0] != signature or history[:len(previous[1])] != previous[1]:
            hand.kongs[seat] = (signature, history)


def _ordinary(hand, state, hu, menu):
    from decision_value import is_rob_kong
    from live_advice.wait_availability import _discarder
    from tile_state import tile_code
    context = state.get('rule_context') or {}
    if (is_rob_kong(state) or state.get('last_kong') or
            (context.get('current_draw') or {}).get('replacement') or
            any(state.get(k) or context.get(k) for k in
                ('gang_shang', 'gang_shang_pao', 'gangshangpao', 'call_transfer', 'rob_kong')) or
            any(name in str(hu.get('fan_name', '')) for name in ('杠上炮', '杠后炮', '抢杠', '呼叫转移', '杠上花'))):
        return False
    source = _discarder(dict(state, pending_actions=list(menu)))
    explicit = state.get('pending_source')
    if source is None or (explicit is not None and (type(explicit) is not int or source != explicit)):
        return False
    after_kong = hand.kongs.get(source)
    if after_kong is not None:
        history = tuple(tile_code(t) for t in state['discards'].get(str(source), state['discards'].get(source, [])))
        at_kong = after_kong[1]
        if history[:len(at_kong)] != at_kong or len(history) < len(at_kong) + 2:
            return False
    return True


def _estimate(body, response, hand, menu):
    from decider import label_of
    from tile_state import tile_code
    from training.recorded_native_profile import CONTROLS
    state = body['state']
    analysis = response.get('analysis') or {}
    hu = analysis.get('hu_value') or {}
    if analysis.get('exchange_wait_bounds'):
        # Historical training omitted the confirmed exchange. Its wait-location
        # estimates cannot justify a second numerical forecast for this offer.
        return None
    if (response.get('action_type') != 'hu' or not menu.intersection({'guo', 'pass'}) or
            state.get('is_my_turn') is not False or hu.get('status') != 'complete' or
            hu.get('win_kind') != 'discard_win' or hu.get('pass_offered') is not True or
            type(hu.get('estimated_payer_count')) is not int or hu['estimated_payer_count'] != 1 or
            body.get('coop_huanpai') is not False or not controls_match(body, CONTROLS) or
            not _ordinary(hand, state, hu, menu) or not available()):
        return None
    manual = analysis.get('win_cash_status') or {}
    if manual.get('human_confirmation_required', True) is not True:
        return None
    cash = hu.get('estimated_total_income')
    if (type(cash) not in (float, int) or not math.isfinite(cash) or cash <= 0 or
            hu.get('known_pattern_per_payer_estimate', cash) != cash):
        return None
    offered = tile_code(state['river'][-1])
    if offered is None or response.get('tile_label', label_of(offered)) != label_of(offered):
        return None
    offer = state.get('win_offer')
    if offer is not None and (offer.get('kind') != 'hu' or type(offer.get('payers')) is not int or
                              offer['payers'] != 1 or any(type(offer.get(k)) not in (float, int) or
                              offer[k] != cash for k in ('payment_per_payer', 'total_income'))):
        return None
    active = [s for s in range(4) if s != state['my_index'] and s not in state['won_players']]
    actual = hu.get('active_opponents')
    if not isinstance(actual, list) or any(type(s) is not int for s in actual) or sorted(actual) != active:
        return None
    row = policy.observe(body, stock_evidence.coefficients())
    if row['cash'] != cash or row['payers'] != len(active):
        return None
    predictions, delta = policy.forecast([row], _model())
    p = np.asarray(predictions[0])
    net = float(delta[0])
    if (p.shape != (3,) or not np.isfinite(p).all() or min(p) < 0 or max(p) > 1 or
            not math.isclose(float(sum(p)), 1., abs_tol=1e-8) or not math.isfinite(net)):
        return None
    text = (f'现在接炮由放炮者一家付，按已识别牌型约收{cash:g}倍底分。\n'
            f'若点过，同设置模拟至本局结束，未胡约{p[0]:.1%}，后来接炮约{p[1]:.1%}，'
            f'自摸约{p[2]:.1%}。按底分1计，点过比现在胡的预计整局净分差为{net:+.2f}分。胡或过由你确认。')
    result = dict(mode='scenario_only', probabilities=dict(zip(OUTCOMES, map(float, p))),
                  predicted_guo_minus_hu=net, human_confirmation_required=True, display_text=text)
    payer = study_advice.payer_scenario(row, policy.FEATURES)
    if payer:
        result['actual_payer_comparison'] = payer
        result['display_text'] += '\n' + payer['display_text']
    return result


class FirstRonAdvice:
    def __init__(self, capacity=256):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError('capacity must be positive')
        self.capacity = capacity
        self._hands = OrderedDict()
        self._lock = RLock()

    def review(self, body, response):
        try:
            state = body['state']
            menu = set(body.get('available') or [])
            key = _hand_key(body, state)
            if key is None:
                return response
            with self._lock:
                hand = self._hands.get(key)
                if hand is None:
                    hand = _Hand(False)
                    self._hands[key] = hand
                    if len(self._hands) > self.capacity:
                        self._hands.popitem(last=False)
                self._hands.move_to_end(key)
                if hand.ended:
                    return response
                if not hand.opened:
                    if _opening(state, menu, response.get('action_type')):
                        hand.opened = True
                    elif (state.get('river') or state.get('melds') or state.get('game_over') or
                          state.get('won_players') or (menu - OPENING - {'wait'})):
                        # A reconnect halfway through cannot prove the next Hu is the first.
                        hand.ended = True
                    return response
                if state.get('game_over') or state['my_index'] in (state.get('won_players') or []):
                    hand.ended = True
                    return response
                _update_kongs(hand, state)
                if not menu.intersection({'hu', 'tang'}):
                    if hand.first is not None:
                        hand.ended = True
                    return response
                # A self-draw choice does not establish a first discard-win offer.
                if state.get('is_my_turn') is True:
                    if hand.first is not None:
                        hand.ended = True
                    return response
                token = _offer_key(state)
                if hand.first is not None and token != hand.first:
                    hand.ended = True
                    return response
                hand.first = token
                try:
                    estimate = _estimate(body, response, hand, menu)
                except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError, ImportError):
                    estimate = None
                if estimate is None:
                    hand.ended = True
                    return response
                analysis = response['analysis']
                old = str(analysis.get('explanation') or '')
                receipt = estimate['display_text'].split('\n', 1)[0]
                if old.startswith(estimate['display_text']):
                    old = old[len(estimate['display_text']):].lstrip()
                elif old.startswith(receipt):
                    old = old[len(receipt):].lstrip()
                text = '\n'.join(filter(None, (estimate['display_text'], old)))[:480]
                return dict(response, analysis=dict(analysis, ron_outcome_estimate=estimate, explanation=text))
        except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError, ImportError):
            return response

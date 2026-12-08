"""Read-only estimate of wait locations for compatible friend-room boards."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from live_advice import evening_room_scoring
from srv.room_rules import fingerprint
from training import public_stock_allocation as allocation

MODEL = Path(__file__).resolve().parents[1]/'artifacts/public-stock-20261119/model.json'
MODEL_SHA = 'a029a33102e9ddabe7fcb622a675bc2fc4c82b851ebd6532593c58eb066b8469'


@lru_cache(maxsize=1)
def coefficients():
    try:
        raw = MODEL.read_bytes()
        if sha256(raw).hexdigest() != MODEL_SHA:
            return None
        data = json.loads(raw)
        if (data['source_sha256'] != sha256(Path(allocation.__file__).read_bytes()).hexdigest()
                or data['features'] != list(allocation.FEATURES)):
            return None
        weights = np.array(data['coefficients'],dtype=float)
        if weights.shape != (len(allocation.FEATURES),) or not np.isfinite(weights).all():
            return None
        return weights
    except (OSError, ValueError, KeyError, TypeError):
        return None


def estimate(state, waits, exchange_bounds=None):
    """Drawn tile stays in the acting hand. Only the table's unseen copies are allocated."""
    from live_advice.wait_availability import _discarder
    weights = coefficients()
    if (weights is None or not waits or not isinstance(state,dict) or
            fingerprint(state.get('room_options') or {}) != evening_room_scoring.RULES_SHA256):
        return None
    response = state.get('is_my_turn') is False
    try:
        if response and _discarder(state) is None:
            return None
        inputs = allocation.public_inputs(state, after_discard=response)
        if inputs is None:
            return None
        features, stock, caps, seats = inputs
        if any(type(c) is not int or not 0<=c<27 or stock[c]!=r['unseen'] for c,r in waits.items()):
            return None
        counts = allocation.distribute(features,stock,caps,weights)
        if exchange_bounds:
            from live_advice import exchange_stock
            counts = exchange_stock.condition(counts, stock, caps, exchange_stock.with_columns(exchange_bounds, seats))
            if counts is None:
                return None
        if (not np.isfinite(counts).all() or not np.allclose(counts.sum(1),stock,atol=1e-6,rtol=0)
                or not np.allclose(counts.sum(0),caps,atol=1e-6,rtol=0)):
            return None
        tiles = {c:dict(wall=float(counts[c,0]), concealed_by_seat={
            s:float(counts[c,i]) for i,s in enumerate(seats,1)}) for c in waits}
        result = dict(model=MODEL_SHA, wall_tiles=int(caps[0]), tiles=tiles,
                      retired=list(state['won_players']), basis='公开库存与各家暗手张数，按模拟牌局校准')
        if exchange_bounds:
            result['conditioned_on_exchange'] = True
        return result
    except (ArithmeticError, IndexError, KeyError, TypeError, ValueError):
        return None

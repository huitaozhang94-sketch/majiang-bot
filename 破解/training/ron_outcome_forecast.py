"""Estimate complete Guo-minus-Hu cash via mutually exclusive later win outcomes."""
import numpy as np

from live_advice.evening_room_scoring import RULES_SHA256
from srv.room_rules import fingerprint
from training.public_stock_allocation import public_inputs, distribute
from training.public_win_search import _canonical_state
from training.ron_table_context import describe
from training.terminal_features import PUBLIC_FIELDS


FEATURES = (
    'current_cash', 'payers', 'wall', 'own_draws', 'wait_types', 'wait_copies',
    'wall_waits', 'live_seat_waits', 'draw_opportunities', 'ron_value', 'zimo_value',
    'higher_before_draw', 'ordinary_release', 'flush_threat', 'exposed_groups',
    'opponent_open_suit', 'retired_waits',
)


def observe(body, coefficients):
    from tile_state import tile_code
    from public_feasibility import inventory_evidence
    import decision_value as V
    raw = body['state']
    if fingerprint(raw.get('room_options')) != RULES_SHA256:
        raise ValueError('different room rules')
    detail = describe(body)
    budget = detail['features']
    if not detail['wall'] or not detail['waits']:
        raise ValueError('no source for fixed wait')
    public = {k:v for k,v in raw.items() if k in PUBLIC_FIELDS}
    state = _canonical_state({'state':public})
    if raw.get('stage') == 'hu_response' and isinstance(raw.get('opponent_melds'), list):
        state['present_seats'] = list(range(4))
    state.update(game_over=False, remaining_tiles=detail['wall'])
    import room_rules
    state = room_rules.bind(dict(state=state,room=body.get('room')))['state']
    inputs = public_inputs(state, after_discard=True)
    if inputs is None:
        raise ValueError('ambiguous public stock')
    features, stock, capacities, peers = inputs
    location = distribute(features, stock, capacities, coefficients)
    if (not np.isfinite(location).all() or np.max(abs(location.sum(1)-stock))>1e-6
            or np.max(abs(location.sum(0)-capacities))>1e-6):
        raise ValueError('unbalanced location estimate')
    active, wall, current = detail['active'], detail['wall'], budget['cash_now']
    hand = [tile_code(t) for t in state['hand']]
    waits = V.live_waits(hand,len(state['melds']),state,inventory_evidence(state)['counts'])
    codes = sorted(waits)
    if codes != detail['waits']:
        raise ValueError('waits differ from public budget')
    wall_waits = sum(location[c,0] for c in codes)
    live_waits = sum(location[c,i] for i,seat in enumerate(peers,1) if seat in active for c in codes)
    total = sum(stock[c] for c in codes)
    ron_value = sum(min(32,waits[c]['fan'])*stock[c] for c in codes)/total
    zimo_value = sum(min(32,2*waits[c]['fan'])*location[c,0] for c in codes)/max(wall_waits,1e-9)
    groups = [state['opponent_melds'].get(str(seat),[]) for seat in active]
    same_suit = max((sum(tile_code(g['tiles'][0])//9==suit for g in melds)
                     for melds in groups for suit in range(3)), default=0)
    vector = [np.log2(current),len(active),wall,budget['own_turns_remaining'],len(codes),total,
              wall_waits,live_waits,wall_waits*budget['own_turns_remaining']/wall,
              np.log2(max(1,ron_value)),np.log2(max(1,zimo_value*len(active))),
              np.log1p(budget['before_draw_release_cash']),np.log1p(budget['after_draw_release_cash']),
              budget['max_flush_threat'],max(map(len,groups)),same_suit,total-wall_waits-live_waits]
    return dict(x=np.asarray(vector,dtype=float),cash=float(current),payers=len(active),
                wall_waits=wall_waits,waits=codes)


def design(rows, model):
    x = np.stack([row['x'] for row in rows])
    return np.column_stack((np.ones(len(x)), np.clip((x-model['mean'])/model['scale'],-5,5)))


def ridge(x, y, weights, strength):
    normal = x.T @ (weights[:,None]*x) + np.diag([1e-9]+[strength]*(x.shape[1]-1))
    return np.linalg.solve(normal, x.T@(weights*y))


def fit(rows, weights, labels):
    x = np.stack([r['x'] for r in rows])
    mean = np.average(x,axis=0,weights=weights)
    scale = np.maximum(np.sqrt(np.average((x-mean)**2,axis=0,weights=weights)),.02)
    model = dict(features=list(FEATURES),mean=mean.tolist(),scale=scale.tolist())
    basis = design(rows,model)
    event = labels[:,0].astype(int)
    targets = np.eye(3)[event]
    prior = np.average(targets,axis=0,weights=weights)
    beta = np.zeros((basis.shape[1],3))
    beta[0] = np.log(prior)
    # Fixed regularization, trained on all outcomes including the zero-receipt hands.
    for _ in range(500):
        p = probabilities(basis,beta)
        grad = basis.T @ (weights[:,None]*(p-targets))/weights.sum()
        grad[1:] += .06*beta[1:]
        beta -= .18*grad
    model.update(logits=beta.tolist(),prior=prior.tolist(),value={})
    for k in (1,2):
        mask = event==k
        model['value'][str(k)] = ridge(basis[mask],labels[mask,1],weights[mask],16.).tolist()
    model['other'] = ridge(basis,labels[:,2],weights,28.).tolist()
    return model


def probabilities(x, beta):
    logits = x @ beta
    masses = np.exp(logits-logits.max(axis=1,keepdims=True))
    return masses/masses.sum(axis=1,keepdims=True)


def forecast(rows, model):
    basis = design(rows,model)
    p = probabilities(basis,model['logits'])
    ron = np.clip(basis@model['value']['1'],1,32)
    zimo = np.clip(basis@model['value']['2'],1,[32*r['payers'] for r in rows])
    other = basis @ model['other']
    net = p[:,1]*ron + p[:,2]*zimo + other - [r['cash'] for r in rows]
    return p, net

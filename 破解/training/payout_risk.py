"""Research-only expected immediate ron payments from public observations.

Simulated concealed tiles may determine labels, never feature inputs. This
predicts a response window, not whole-game EV or calibrated live-room odds.
"""
from collections import Counter
import math
import numpy as np
from . import observed_risk as O

LABEL = 'simulated_immediate_ron_and_call_transfer_base1_cap32'
MAX_LOSS = 114.  # Three 32 payments plus three transfers of a 6-point kong.
FEATURE_NAMES = O.FEATURE_NAMES + ['own_public_quads_div4', 'replacement_draw',
    'candidate_suit_conf_times_threat', 'candidate_suit_conf_times_melds_div4']


def public_features(state, code):
    result = O.public_features(state, code)
    import infer as I
    import defense as D
    from engine.draw_context import current_draw_tile
    own = state['my_index']
    active = D.alive_opponents(state, own)
    profiles = I.infer_all({k: state[k] for k in O.PUBLIC_KEYS if k in state}, own)
    same = [profiles[p] for p in active if p in profiles and profiles[p]['main_suit'] == code // 9]
    quads = sum(len(m.get('tiles', [])) == 4 for m in state.get('melds', []))
    result['x'] += [quads / 4, float(current_draw_tile(state) is not None),
                    max((p['main_conf'] * p['tenpai_prob'] for p in same), default=0.),
                    max((p['main_conf'] * p['n_melds'] / 4 for p in same), default=0.)]
    _inputs([result])
    return result


def _inputs(rows):
    if not rows:
        raise ValueError('nonempty public feature cohort required')
    for r in rows:
        x = r.get('x')
        if (not isinstance(x, list) or len(x) != len(FEATURE_NAMES)
                or any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1 for v in x)
                or x[0] != 1 or type(r.get('hard_zero')) is not bool):
            raise ValueError('finite public24 inputs and explicit physical mask required')
    return np.asarray([r['x'] for r in rows], dtype=float), np.asarray([r['hard_zero'] for r in rows])


def _arrays(rows):
    x, zero = _inputs(rows)
    for r in rows:
        loss = r.get('loss')
        if (type(loss) not in (int, float) or not math.isfinite(loss) or not 0 <= loss <= MAX_LOSS
                or not isinstance(r.get('hand_id'), str) or not isinstance(r.get('root_id'), str)
                or r.get('label_semantics', LABEL) != LABEL or (r['hard_zero'] and loss)):
            raise ValueError('valid grouped immediate-payout labels required')
    # Equal hands, equal decision roots within a hand, equal actions per root.
    # Compute before any masking, retaining the intended public decision mix.
    roots = {h: {r['root_id'] for r in rows if r['hand_id'] == h} for h in {r['hand_id'] for r in rows}}
    sizes = Counter((r['hand_id'], r['root_id']) for r in rows)
    w = np.asarray([len(rows) / (len(roots) * len(roots[r['hand_id']]) * sizes[r['hand_id'], r['root_id']]) for r in rows])
    return x, np.asarray([r['loss'] for r in rows], dtype=float), w, zero


def _irls(x, y, weights, l2, family):
    v = np.zeros(x.shape[1])
    mean = float(weights @ y / weights.sum())
    v[0] = math.log((weights @ y + 1) / (weights.sum() - weights @ y + 1)) if family == 'binary' else math.log(max(mean, 1.))
    regularizer = np.diag([0.] + [l2] * (len(v) - 1))

    def objective(a):
        z = x @ a
        if family == 'binary':
            mu = 1 / (1 + np.exp(-np.clip(z, -700, 700)))
            variance = mu * (1 - mu)
            loss = np.sum(weights * (np.logaddexp(0, z) - y * z))
        else:
            if np.max(z) > 50:
                return float('inf'), None, None
            mu = np.exp(z)
            variance = mu
            loss = np.sum(weights * (mu - y * z))
        g = x.T @ (weights * (mu - y)) + regularizer @ a
        h = x.T @ ((weights * variance)[:, None] * x) + regularizer
        loss += .5 * l2 * (a[1:] @ a[1:])
        if family == 'binary':
            # Beta(1,1)-style intercept pseudo-observations keep finite fits.
            pb = 1 / (1 + math.exp(-float(np.clip(a[0], -700, 700))))
            loss += np.logaddexp(0, a[0]) + np.logaddexp(0, -a[0])
            g[0] += 2 * pb - 1
            h[0, 0] += 2 * pb * (1 - pb)
        return float(loss), g, h

    converged = False
    for iteration in range(1, 81):
        loss, g, h = objective(v)
        if np.max(np.abs(g)) < 1e-8:
            converged = True
            break
        d = np.linalg.solve(h, g)
        descent = float(g @ d)
        if not np.isfinite(d).all() or descent < 0:
            raise ValueError('invalid Newton direction')
        if descent < 1e-12:
            converged = True
            break
        for j in range(40):
            scale = 2. ** -j
            trial = v - scale * d
            if objective(trial)[0] <= loss - 1e-4 * scale * descent:
                v = trial
                break
        else:
            raise ValueError('line search failed')
    return {'weights': v.tolist(), 'iterations': iteration, 'converged': converged}


def fit(rows, *, l2=1.):
    x, loss, weights, zero = _arrays(rows)
    if type(l2) not in (int, float) or not math.isfinite(l2) or l2 <= 0:
        raise ValueError('positive fixed regularization required')
    eligible, positive = ~zero, loss > 0
    if eligible.sum() < 2 or positive.sum() < 2:
        raise ValueError('insufficient eligible or positive payout observations')
    probability = _irls(x[eligible], positive[eligible].astype(float), weights[eligible], l2, 'binary')
    severity = _irls(x[positive], loss[positive], weights[positive], l2, 'positive_poisson')
    if not probability['converged'] or not severity['converged']:
        raise ValueError('model optimization did not converge')
    mass = weights[eligible].sum()
    return {'kind': 'simulated-public-payout-hurdle-v1', 'label': LABEL, 'feature_names': FEATURE_NAMES,
            'probability': probability, 'severity': severity, 'l2': l2,
            'constant_probability': float((weights @ positive + 1) / (mass + 2)),
            'constant_severity': float(np.average(loss[positive], weights=weights[positive])),
            'rows': len(rows), 'hands': len({r['hand_id'] for r in rows}),
            'roots': len({(r['hand_id'], r['root_id']) for r in rows}), 'positives': int(positive.sum()),
            'weighting': 'equal_hand_equal_root_equal_action_before_masks', 'production_enabled': False}


def predict(model, rows, *, constant=False):
    x, zero = _inputs(rows)
    if model.get('kind') != 'simulated-public-payout-hurdle-v1' or model.get('feature_names') != FEATURE_NAMES:
        raise ValueError('incompatible payout model')
    if constant:
        p = np.full(len(rows), model['constant_probability'])
        severity = np.full(len(rows), model['constant_severity'])
    else:
        a, b = [np.asarray(model[h]['weights']) for h in ('probability', 'severity')]
        if any(w.shape != (len(FEATURE_NAMES),) or not np.isfinite(w).all() for w in (a, b)):
            raise ValueError('invalid model weights')
        p = 1 / (1 + np.exp(-np.clip(x @ a, -700, 700)))
        severity = np.exp(np.clip(x @ b, 0, math.log(MAX_LOSS)))
    p[zero] = 0
    return [{'probability': float(a), 'conditional_loss': float(b), 'expected_loss': float(a * b)} for a, b in zip(p, severity)]


def metrics(rows, predictions):
    _, loss, weights, _ = _arrays(rows)
    if len(rows) != len(predictions):
        raise ValueError('aligned payout predictions required')
    mean = np.asarray([p['expected_loss'] for p in predictions])
    probability = np.asarray([p['probability'] for p in predictions])
    return {'rows': len(rows), 'hands': len({r['hand_id'] for r in rows}), 'positives': int((loss > 0).sum()),
            'loss_mse': float(np.average((mean - loss) ** 2, weights=weights)),
            'loss_mae': float(np.average(abs(mean - loss), weights=weights)),
            'brier': float(np.average((probability - (loss > 0)) ** 2, weights=weights)),
            'predicted_mean_loss': float(np.average(mean, weights=weights)),
            'observed_mean_loss': float(np.average(loss, weights=weights))}

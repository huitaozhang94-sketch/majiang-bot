"""Experimental public-feature trees fitted to paired terminal cash differences.

Tree structures follow squared-loss gradients. Leaf values solve the paired
least-squares problem directly: h(candidate) - h(baseline). This preserves the
action comparison anchor and permits context-dependent feature interactions.
No model in this module is enabled by the live service.
"""
import math

import numpy as np

SCHEMA = 'paired-terminal-cash-trees-v1'


def _matrix(value):
    result = np.asarray(value, dtype=float)
    if result.ndim != 2 or min(result.shape) < 1 or not np.isfinite(result).all():
        raise ValueError('Nonempty finite feature matrix required')
    return result


def _leaves(node, x):
    result = np.empty(len(x), dtype=int)

    def visit(current, ids):
        if 'leaf' in current:
            result[ids] = current['leaf']
        else:
            mask = x[ids, current['feature']] <= current['threshold']
            visit(current['left'], ids[mask])
            visit(current['right'], ids[~mask])

    visit(node, np.arange(len(x)))
    return result


def _structure(x, target, weights, depth, min_leaf):
    leaves = []

    def build(ids, level):
        total = weights[ids].sum()
        average = np.dot(weights[ids], target[ids]) / total
        variance = np.dot(weights[ids], (target[ids] - average)**2)
        if level < depth and len(ids) >= 2*min_leaf and variance > 0:
            best = None
            best_score = -math.inf
            # Deterministic bounded threshold search; no random seed selection.
            for feature in range(x.shape[1]):
                values = np.unique(x[ids, feature])
                if len(values) < 2:
                    continue
                positions = np.unique(np.linspace(0, len(values)-2, min(8, len(values)-1)).astype(int))
                for position in positions:
                    threshold = values[position]/2 + values[position+1]/2
                    mask = x[ids, feature] <= threshold
                    left, right = ids[mask], ids[~mask]
                    if min(len(left), len(right)) < min_leaf:
                        continue
                    wl, wr = weights[left].sum(), weights[right].sum()
                    if min(wl, wr) <= 0:
                        continue
                    score = np.dot(weights[left], target[left])**2/wl + np.dot(weights[right], target[right])**2/wr
                    if score > best_score:
                        best_score = score
                        best = feature, float(threshold), left, right
            if best is not None:
                feature, threshold, left, right = best
                return dict(feature=feature, threshold=threshold,
                            left=build(left, level+1), right=build(right, level+1))
        leaf = dict(leaf=len(leaves), value=0.)
        leaves.append(leaf)
        return leaf

    root = build(np.arange(len(x)), 0)
    return root, leaves


def fit(candidate, baseline, reward, *, weights=None, depth=2, iterations=12,
        learning_rate=0.25, leaf_l2=1., min_leaf=2):
    x, b = _matrix(candidate), _matrix(baseline)
    y = np.asarray(reward, dtype=float)
    w = np.ones(len(x)) if weights is None else np.asarray(weights, dtype=float)
    if (x.shape != b.shape or y.shape != (len(x),) or w.shape != y.shape
            or not np.isfinite(y).all() or not np.isfinite(w).all()
            or (w < 0).any() or w.sum() <= 0):
        raise ValueError('Matched finite pairs, cash labels and nonnegative weights required')
    if (type(depth) is not int or not 1 <= depth <= 4
            or type(iterations) is not int or not 1 <= iterations <= 128
            or type(min_leaf) is not int or min_leaf < 1
            or not math.isfinite(learning_rate) or not 0 < learning_rate <= 1
            or not math.isfinite(leaf_l2) or leaf_l2 < 0):
        raise ValueError('Invalid tree fitting configuration')
    keep = w > 0
    x, b, y, w = x[keep], b[keep], y[keep], w[keep]
    # Keep regularization meaningful for equal-hand/root weights supplied by
    # the dataset adapter without changing their relative importance.
    w = w * len(w) / w.sum()
    prediction = np.zeros(len(y))
    model = dict(schema=SCHEMA, feature_count=x.shape[1], trees=[],
                 config=dict(depth=depth, iterations=iterations, learning_rate=learning_rate,
                             leaf_l2=leaf_l2, min_leaf=min_leaf),
                 training_loss=[float(np.average(y*y, weights=w))],
                 profit_improvement_proven=False, production_enabled=False)
    for _ in range(iterations):
        residual = y - prediction
        if not np.any(residual):
            break
        node, leaves = _structure(np.concatenate([x, b]), np.concatenate([residual, -residual]),
                                  np.concatenate([w, w]), depth, min_leaf)
        z = np.zeros((len(y), len(leaves)))
        ids = np.arange(len(y))
        z[ids, _leaves(node, x)] += 1
        z[ids, _leaves(node, b)] -= 1
        if not np.any(z):
            break
        design = z * np.sqrt(w[:, None])
        target = residual * np.sqrt(w)
        # lstsq also covers the singular unregularized leaf-offset direction.
        if leaf_l2:
            design = np.concatenate([design, math.sqrt(leaf_l2)*np.eye(len(leaves))])
            target = np.concatenate([target, np.zeros(len(leaves))])
        values = learning_rate*np.linalg.lstsq(design, target, rcond=None)[0]
        new_prediction = prediction + z @ values
        loss = float(np.average((y-new_prediction)**2, weights=w))
        if loss >= model['training_loss'][-1]:
            break
        for leaf, value in zip(leaves, values):
            leaf['value'] = float(value)
        model['trees'].append(node)
        model['training_loss'].append(loss)
        prediction = new_prediction
    return model


def _validate(model, width):
    if (model.get('schema') != SCHEMA or type(model.get('feature_count')) is not int
            or model['feature_count'] != width or not isinstance(model.get('trees'), list)
            or len(model['trees']) > 128):
        raise ValueError('Compatible paired cash tree model required')

    def visit(node, level, leaves):
        if not isinstance(node, dict) or level > 4:
            raise ValueError('Invalid tree node')
        if 'leaf' in node:
            if (set(node) != {'leaf', 'value'} or type(node['leaf']) is not int
                    or node['leaf'] != len(leaves) or not math.isfinite(node['value'])):
                raise ValueError('Invalid ordered finite tree leaf')
            leaves.append(node['value'])
        else:
            if (set(node) != {'feature', 'threshold', 'left', 'right'}
                    or type(node['feature']) is not int or not 0 <= node['feature'] < width
                    or not math.isfinite(node['threshold'])):
                raise ValueError('Invalid tree split')
            visit(node['left'], level+1, leaves)
            visit(node['right'], level+1, leaves)

    result = []
    for node in model['trees']:
        values = []
        visit(node, 0, values)
        result.append(np.asarray(values))
    return result


def predict_pairs(model, candidate, baseline):
    x, b = _matrix(candidate), _matrix(baseline)
    if x.shape != b.shape:
        raise ValueError('Matched feature pairs required')
    leaves = _validate(model, x.shape[1])
    prediction, magnitude = np.zeros(len(x)), np.zeros(len(x))
    for node, values in zip(model['trees'], leaves):
        difference = values[_leaves(node, x)] - values[_leaves(node, b)]
        prediction += difference
        magnitude += np.abs(difference)
    # Remove only the accumulated floating-point rounding envelope at zero.
    prediction[np.abs(prediction) <= np.finfo(float).eps * (len(leaves)+1) * magnitude] = 0.
    return prediction.tolist()


def predict_pool(model, vectors, *, baseline_index):
    x = _matrix(vectors)
    if type(baseline_index) is not int or not 0 <= baseline_index < len(x):
        raise ValueError('Current legal baseline index required')
    result = predict_pairs(model, x, np.repeat(x[baseline_index:baseline_index+1], len(x), axis=0))
    result[baseline_index] = 0.
    return result

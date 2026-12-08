"""Read-only comparisons from frozen strategy studies, using public inputs."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import runpy

import numpy as np

from live_advice import lack_stock_bounds, stock_evidence


DIAGNOSTICS = Path(__file__).resolve().parents[1] / 'diagnostics'
RELEASE = '20261119-ready-risk-price'
ROUTE = '20261119-route-transfer'
STOCK = '20261119-constrained-wait-stock'
PAYER = '20261119-realized-payer-ron'
VERSION = 'public-study-comparisons-v1'

HASHES = {
    f'{RELEASE}/protocol.json': 'c7793b13694acecebb1b0580d4b0e593ee16a3a797c3ba81ad1d8eb8147374e3',
    f'{ROUTE}/results.json': 'd36f9f493cb77aee8c16bffa6139bd2d44cd101977506b22d0841ffc998d7622',
    '20261119-trained-route-net/v2/features.py': 'a88272f09dea68c29f4b7a628c08b76159830389489fe09f921e9fc7969ac749',
    f'{STOCK}/allocation.py': '02a352d1a2ac0509932f78f875a49181cf419fa834de6b37b89712b08a5a8817',
    f'{STOCK}/wait-specific-model.json': '5c28a1b757b6197d734d335599b40769c554a1231076cd775c53ad2039729bc3',
    f'{PAYER}/model.py': '5db6bee61afc90c7f6b2d56cdc7278cbd15a4ec410b6e9e3a01e3817049e0524',
    f'{PAYER}/model.json': '0b6b15ed0b259cbdf63459372dc56c56885ac7f86bcb1d14cdea62ea951448de',
}


def checked(path, sha):
    file = DIAGNOSTICS / path
    if sha256(file.read_bytes()).hexdigest() != sha:
        raise ValueError('Study source differs from the validated file')
    return file


@lru_cache(maxsize=1)
def payer_forecast():
    code = checked(f'{PAYER}/model.py', HASHES[f'{PAYER}/model.py'])
    data = checked(f'{PAYER}/model.json', HASHES[f'{PAYER}/model.json'])
    return runpy.run_path(str(code))['forecast'], json.loads(data.read_bytes())


def payer_scenario(row, features):
    """Use only the exact first-ron observation already verified by its caller."""
    try:
        forecast, model = payer_forecast()
        if model['features'] != list(features):
            return None
        p, delta, own, other = forecast([row], model)
        values = p[0].tolist()
        if not np.isfinite([*values,delta[0],own[0],other[0]]).all():
            return None
    except (ArithmeticError, AssertionError, ImportError, KeyError, OSError, TypeError, ValueError):
        return None
    total = sum(values[2:])
    if total <= 0:
        return None
    counts = {i: values[i+1]/total for i in range(1,row['payers']+1)}
    outcomes = '、'.join(f'{i}家{prob:.0%}' for i,prob in counts.items())
    text = f'若过后自摸，按实际付款人数估计：{outcomes}。这套估值的过胡净分差{delta[0]:+.2f}分，仅供参考。'
    return dict(mode='advice_only', current_payers=row['payers'], conditional_self_draw_payers=counts,
                estimated_guo_minus_hu=float(delta[0]), human_confirmation_required=True, display_text=text)


@lru_cache(maxsize=1)
def _ready_estimator():
    plan = json.loads(checked(f'{RELEASE}/protocol.json', HASHES[f'{RELEASE}/protocol.json']).read_bytes())
    for path, digest in plan['files'].items():
        checked(path, digest)
    # The ready driver imports the panel-return experiment for shared helpers.
    prior = json.loads((DIAGNOSTICS/'20261119-ron-panel-return/protocol.json').read_bytes())
    checked('20261119-ron-panel-return/experiment.py',prior['driver_sha'])
    experiment = runpy.run_path(str(DIAGNOSTICS/RELEASE/'experiment.py'))
    fit = runpy.run_path(str(experiment['RELEASE']/'fit.py'))
    coefficients = experiment['read'](experiment['RELEASE']/'coefficients.json')
    if list(fit['FEATURES']) != coefficients['features']:
        raise ValueError('Unsupported release features')
    return (experiment['compare'],fit['encode'],np.asarray(coefficients['public_board']),
            experiment['read'](experiment['PAYOUT']))


def _ready(body,response,core):
    compare,encode,release,payout = _ready_estimator()
    result = compare(body,response,core,encode,release,payout)
    if result is None:
        return None
    base = result['old']
    other = result['chosen']['priced']
    if other == base:
        return None
    rows = result['rows']
    a,b = rows[base],rows[other]
    name = core.A.human(core.label_of(other))
    note = f'换听备选打{name}，预计一轮净值{a["priced"]:.2f}→{b["priced"]:.2f}，预估即时点炮赔付{a["expected_loss"]:.2f}→{b["expected_loss"]:.2f}倍底分。'
    return dict(baseline=core.label_of(base), alternative=core.label_of(other), mode='advice_only',
                base_metrics=a, alternative_metrics=b, display_text=note)


@lru_cache(maxsize=1)
def _route_estimator():
    path = '20261119-trained-route-net/v2/features.py'
    choices = runpy.run_path(str(checked(path,HASHES[path])))['choices']
    spec = json.loads(checked(f'{ROUTE}/results.json',HASHES[f'{ROUTE}/results.json']).read_bytes())
    keys = tuple('clear_triplet_material' if k=='clear_triplets' else k for k in spec['columns'])
    return choices,keys,np.asarray(spec['results']['direction_cash']['fit']),spec['margin']


def _route(body,response,core):
    choices,keys,weights,margin = _route_estimator()
    result = choices(body,response,core)
    if result is None:
        return None
    base = result['old']
    rows = result['actions']
    a = rows[base]
    scores = {
        t:float(np.sign(np.round([row[k]-a[k] for k in keys],10))@weights)
        for t,row in rows.items() if row['distance']==a['distance']
    }
    other = max(scores,key=lambda c:(scores[c],c==base,-c))
    if other==base or scores[other]<margin:
        return None
    b = rows[other]
    changed = [text for key,text in (('pairs','对子'),('triplets','刻子'),('flush','同门材料'),
               ('clear_triplet_material','清对材料'),('straight','一条龙材料')) if b[key]>a[key]]
    name = core.A.human(core.label_of(other))
    material = '，多保留'+'、'.join(changed) if changed else ''
    note = f'同向听备选打{name}{material}，点炮风险指标{a["risk"]:.2f}→{b["risk"]:.2f}。训练结果仅供参考。'
    return dict(mode='advice_only',baseline=core.label_of(base),alternative=core.label_of(other),
                materials=changed,baseline_risk=a['risk'],alternative_risk=b['risk'],display_text=note)


@lru_cache(maxsize=1)
def _stock_estimator():
    functions = runpy.run_path(str(checked(f'{STOCK}/allocation.py',HASHES[f'{STOCK}/allocation.py'])))
    model = json.loads(checked(f'{STOCK}/wait-specific-model.json',HASHES[f'{STOCK}/wait-specific-model.json']).read_bytes())
    return functions['assign'], functions['feasible_support'],model['weight_on_soft_model']


def _stock(body,response,core):
    original = response['analysis'].get('wait_inventory') or {}
    waits = original.get('waits') or []
    if not waits or response['analysis'].get('exchange_wait_bounds'):
        return None
    exact = lack_stock_bounds.inspect(body)
    state = body['state']
    context = stock_evidence.allocation.public_inputs(state,after_discard=False) if exact else None
    weights = stock_evidence.coefficients()
    if context is None or weights is None:
        return None
    assign,support,alpha = _stock_estimator()
    f,stock,caps,seats = context
    allowed = np.ones((27,4),dtype=bool)
    for c,tile in exact['tiles'].items():
        for seat in tile['excluded']:
            allowed[c,1+seats.index(seat)] = False
    allowed = support(stock,caps,allowed)
    if allowed is None:
        return None
    flat, flat_valid = assign(f,stock,caps,np.zeros_like(weights),allowed)
    fitted, fit_valid = assign(f,stock,caps,weights,allowed)
    if not (flat_valid and fit_valid):
        return None
    estimate = (1-alpha)*flat+alpha*fitted
    tiles = {}
    for row in waits:
        code = core.MS._label_code(row.get('tile'))
        if code is None or row['unseen']!=stock[code]:
            return None
        tiles[row['tile']] = dict(estimated_wall=float(estimate[code,0]),
            estimated_concealed={s:float(estimate[code,i]) for i,s in enumerate(seats,1)})
    text = '听张校准备查，预计在墙：' + '、'.join(
        f'{core.A.human(label)}约{v["estimated_wall"]:.1f}张' for label,v in list(tiles.items())[:4]) + '。'
    return dict(mode='advice_only',tiles=tiles,display_text=text)


def annotate(body,response,core):
    if response.get('action_type')!='discard' or body.get('available')!=['discard']:
        return response
    analysis = dict(response.get('analysis') or {})
    settings = body.get('big_hand') or {}
    plan = body.get('manual_plan') or {}
    if (not isinstance(plan,dict) or not isinstance(settings,dict)
            or plan.get('mode','auto')!='auto' or settings.get('level')!=2 or body.get('use_rl')
            or body.get('cooperative')):
        return response
    shanten = analysis.get('shanten')
    operations = [('ready_comparison',_ready),('wait_calibration',_stock)] if shanten==0 else (
        [('route_comparison',_route)] if shanten in (1,2) else [])
    comparisons = {}
    for key,op in operations:
        try:
            value = op(body,response,core)
        except (ArithmeticError, AssertionError, AttributeError, ImportError, IndexError, KeyError,
                OSError, TypeError, ValueError):
            continue
        if value:
            comparisons[key] = value
    if not comparisons:
        return response
    lines = [row['display_text'] for row in comparisons.values() if row.get('display_text')]
    analysis['study_comparisons'] = dict(comparisons, mode='advice_only', automatic_override=False)
    if lines:
        analysis['explanation'] = '\n'.join([*lines,analysis.get('explanation') or ''])[:480]
    return dict(response,analysis=analysis)

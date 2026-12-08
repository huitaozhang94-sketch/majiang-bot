"""Report a third-draw continuation without changing the chosen action."""

from concurrent.futures import ThreadPoolExecutor
import json
from math import isfinite
from threading import Lock
from time import monotonic

from live_advice.public_wall import snapshot_wall
from srv.tile_state import tile_code


VERSION = 'three-draw-public-advice-v2'
FIELDS = ('net_value','ron_win_value','self_draw_win_value','risk_cost',
          'rival_self_draw_cost','third_draw_win_value')
MAX_SECONDS = 4.


class BackgroundComparison:
    """One outstanding preview and one cached board, with no request backlog."""

    def __init__(self, compare):
        self._compare = compare
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='three-draw')
        self._lock = Lock()
        self._key = self._job = None

    def __call__(self, state, hand, meld_k, choices, deadline, *, horizon, wall_range):
        key = json.dumps([state,hand,meld_k,choices,horizon,wall_range],sort_keys=True)
        with self._lock:
            if self._job is not None and self._key == key:
                if self._job.done():
                    return self._job.result()
                return {'complete':False}
            if self._job is None or self._job.done():
                self._key = key
                self._job = self._executor.submit(
                    self._compare,state,hand,meld_k,choices,deadline,horizon=horizon,wall_range=wall_range,
                )
        return {'complete':False}


def review(body, response, core, compare):
    if (body.get('ruleset') != 'sichuan' or body.get('available') != ['discard']
            or response.get('action_type') != 'discard' or body.get('use_rl')
            or body.get('cooperative')
            or (body.get('big_hand') or {}).get('level') not in (1,2)
            or (body.get('manual_plan') or {}).get('mode','auto') != 'auto'):
        return response
    analysis = response.get('analysis') or {}
    try:
        state = core.RR.bind(body)['state']
        me, retired = state['my_index'], state['won_players']
        if (not isinstance(retired,list) or len(retired)>2 or me in retired
                or any(type(p) is not int or p not in range(4) for p in retired)
                or len(set(retired))!=len(retired) or not state.get('is_my_turn')
                or state.get('pending_tile') is not None
                or state.get('stage') not in (None,'discard')
                or any(state.get(k) and state[k] != ['discard'] for k in ('pending_actions','pending','actions'))):
            return response
        opts = state.get('room_options') or {}
        if opts.get('byFengDing') != 5 or opts.get('byZiMoJiaBei') != 2:
            return response
        wall = snapshot_wall(dict(state, won_players=[]))
        if not wall:
            return response
        upper = wall['tiles']
        lower = upper - len(retired)
        hand = list(map(tile_code, state['hand']))
        lack = state.get('dingque_suit')
        if None in hand or type(lack) is not int or any(c//9 == lack for c in hand):
            return response
        labels = {f'Tile({("wan","tong","tiao")[tile//9]},{tile%9+1})':tile for tile in hand}
        base_label = response['tile_label']
        if base_label not in labels:
            return response
        base = labels[base_label]
        shortlist = analysis.get('decision_candidates') or []
        other = next((row['tile'] for row in shortlist
                      if row.get('shanten') in (0,1) and row.get('tile') != base_label
                      and row.get('tile') in labels), None)
        if other is None:
            return response
        alternate = labels[other]
        result = compare(state, hand, len(state['melds']), [base,alternate],
                         monotonic()+MAX_SECONDS, horizon=3, wall_range=(lower,upper))
        rows = result.get('candidates') or {}
        if (not result.get('complete') or not result.get('room_scoring_available')
                or set(rows) != {base,alternate}
                or any(not isfinite(row[k]) for row in rows.values() for k in FIELDS)):
            return response
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return response

    def summary(label, row):
        return (f'打{core.A.human(label)}净值{row["net_value"]:+.2f}'
                f'（接炮{row["ron_win_value"]:.2f}、自摸{row["self_draw_win_value"]:.2f}，'
                f'扣点炮{row["risk_cost"]:.2f}、对手先自摸{row["rival_self_draw_cost"]:.2f}）')

    text = ('三摸试算（倍底分）｜'+summary(base_label,rows[base])+'。'+summary(other,rows[alternate])
            +'。首摸后比较快听与延后听牌的续打净值，碰杠和流局另计。')
    review = dict(mode='advice_only', horizon_own_draws=3, baseline=base_label,
                  comparison_tile=other, display_text=text, calibrated=False,
                  candidates={label:{k:rows[t][k] for k in FIELDS}
                              for label,t in ((base_label,base),(other,alternate))})
    return dict(response,analysis=dict(analysis,three_draw_comparison=review,
                explanation=(text+'\n'+str(analysis.get('explanation') or ''))[:480]))

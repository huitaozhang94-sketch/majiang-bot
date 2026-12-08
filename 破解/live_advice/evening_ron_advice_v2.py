"""Stage exact/continuous first-Ron advice while retaining native human Hu consent.

The release loader must supply a separately audited immutable model. This
module has no startup installation hook and sends no input to a game window.
"""
from collections import OrderedDict
import copy
from fractions import Fraction
import hashlib
import json
import math
import threading

from live_advice.evening_own_actions import controls_match
from live_advice.evening_ron_advice import EveningRonCashAdvice


class EveningRonCashAdviceV2(EveningRonCashAdvice):
    def __init__(self, core, model, decider, producer_source, rules_sha256):
        from training import evening_ron_exact as exact, evening_ron_continuous as continuous
        from training.recorded_native_profile import CONTROLS
        if (model.get('kind') not in (exact.KIND, continuous.KIND)
                or model.get('label_semantics') != exact.LABEL
                or model.get('source_sha256') != producer_source or model.get('rules_sha256') != rules_sha256):
            raise ValueError('Compatible exact/continuous evening Ron model required')
        contract = dict(source_sha256=producer_source, rules_sha256=rules_sha256)
        if model['kind'] == continuous.KIND:
            continuous.predict(model, [1.] + [0.] * (len(continuous.FEATURE_NAMES) - 1), **contract)
        else:
            if (model.get('config') not in exact.CONFIGS or model.get('prior_hand_weight') != exact.PRIOR_HANDS
                    or not isinstance(model.get('values'), dict) or not isinstance(model.get('rational_values'), dict)
                    or set(model['values']) != set(model['rational_values'])):
                raise ValueError('Exact rational cash table required')
            for group, pair in model['rational_values'].items():
                if (not isinstance(pair, list) or len(pair) != 2 or any(type(value) is not int for value in pair)
                        or pair[1] <= 0 or not math.isfinite(model['values'][group])
                        or model['values'][group] != float(Fraction(*pair))):
                    raise ValueError('Cash table differs from exact rational values')
        self.core, self.decider, self.contract = core, decider, contract
        self.model, self.controls = copy.deepcopy(model), copy.deepcopy(CONTROLS)
        self.exact, self.continuous = exact, continuous
        self.lock, self.hands = threading.RLock(), OrderedDict()

    def forecast(self, observation):
        budget = self.exact.context.public_budget(observation)
        vector = self.continuous.features.features(observation, {'type': 'hu'})
        if self.model['kind'] == self.exact.KIND:
            value = self.exact.predict(self.model, budget, **self.contract)
        else:
            value = self.continuous.predict(self.model, vector, **self.contract)
        vector_sha = hashlib.sha256(json.dumps(vector, sort_keys=True, separators=(',', ':'),
                                               allow_nan=False).encode()).hexdigest()
        return value, budget, vector_sha

    def enrich(self, body, response):
        from training.public_win_search import _canonical_state
        from training.combined_pass_environment import RESPONSE_SEMANTICS
        state, plan = body.get('state') or {}, body.get('manual_plan') or {}
        scope, seat = plan.get('scope_id'), state.get('my_index')
        if not isinstance(scope, str) or not scope or type(seat) is not int or seat not in range(4):
            return response
        key = (str(body.get('device_id')), scope, seat, body.get('diagnostic') is True)
        menu = {'guo' if action == 'pass' else 'hu' if action == 'tang' else action
                for action in body.get('available') or []}
        opening = bool(menu & {'huanpai', 'dingque', 'dingquewan', 'dingquetong', 'dingquetiao'})
        with self.lock:
            entry = self.hands.get(key)
            if entry is None:
                entry = dict(started=opening, offer=None, finished=False)
                self.hands[key] = entry
                if len(self.hands) > 256:
                    self.hands.popitem(last=False)
            if state.get('game_over') or seat in (state.get('won_players') or []):
                entry['finished'] = True
            if opening or state.get('is_my_turn') is not False:
                return response
            if not {'hu', 'guo'} <= menu:
                return response
            if not entry['started']:
                return self.status(response, 'untracked_hand', '本局开局记录不足，胡／过采用原生建议。')
            if entry['finished']:
                return self.status(response, 'later_offer', '本模型只比较首次接炮机会，当前采用原生建议。')
            if response.get('action_type') != 'hu':
                entry['finished'] = True
                return self.status(response, 'native_win_unvalidated', '当前来牌尚未通过原生胡牌校验。')
            hand = self.decider.hand_from_state(state)
            melds = self.decider.meld_k_from_state(state)
            tile, _ = self.decider._offered_tile(state, menu, hand, melds)
            if (len(hand) + 3 * melds != 13 or tile is None
                    or not self.decider.E.is_hu(hand + [tile], melds)
                    or not self.decider._hu_suits_ok(hand, state, extra=tile)):
                entry['finished'] = True
                return self.status(response, 'native_win_unvalidated', '当前手牌或来牌信息不足，胡／过采用原生建议。')
            identity = [state.get('hand'), state.get('melds'), state.get('river'), state.get('discards'),
                        tile, state.get('pending_source'), state.get('pending_kind')]
            token = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
            if entry['offer'] is not None and entry['offer'] != token:
                entry['finished'] = True
                return self.status(response, 'later_offer', '本模型只比较首次接炮机会，当前采用原生建议。')
            entry['offer'] = token
            if not controls_match(body, self.controls):
                return self.status(response, 'configuration_mismatch', '当前策略设置或房规与收益模型不同，采用原生建议。')
            projected = copy.deepcopy(state)
            suit, rank = self.decider.engine_to_tile(tile)
            projected.update(current_tile=dict(suit=suit, rank=rank), pending_tile=dict(suit=suit, rank=rank),
                             passed_win_rule='higher_until_draw', response_semantics=RESPONSE_SEMANTICS)
            observation = dict(state=_canonical_state(dict(state=projected)), available=['hu', 'guo'], room=body.get('room'))
            delta, budget, vector_sha = self.forecast(observation)
            result = copy.deepcopy(response)
            analysis = result.setdefault('analysis', {})
            suggestion = 'guo' if delta > 0 else 'hu'
            analysis['win_cash_advice'] = dict(applicable=True, suggested_action=dict(type=suggestion),
                predicted_future_cash_delta=delta, public_features=budget, public_vector_sha256=vector_sha,
                probability_calibrated=False, cash_estimate_is_simulated=True,
                human_confirmation_required=True, execution_authorized=False,
                source=self.contract['source_sha256'], model_kind=self.model['kind'], room=str(body.get('room')))
            analysis['win_cash_status'] = dict(enabled=True, reason_code='advice_ready',
                human_confirmation_required=True, message='当前房规与胡／过收益模型已匹配。')
            choice = '考虑过，当前仍可确认胡' if suggestion == 'guo' else '接当前这张胡牌'
            text = f'终局模拟建议{choice}。继续打相对现在胡的净分差估计 {delta:+.2f}。'
            text += '\n胡／过由你确认。点过同时放弃本次胡、碰、杠，加番后可再接炮。'
            analysis['explanation'] = text + '\n\n' + str(analysis.get('explanation') or '')
            return result

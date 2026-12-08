"""Manual first-Ron advice from a separately validated evening cash model."""
from collections import OrderedDict
import copy
import hashlib
import json
import threading

from live_advice.evening_own_actions import controls_match


class EveningRonCashAdvice:
    def __init__(self, core, model, decider, producer_source, rules_sha256):
        from training import evening_ron_model as learner
        from training.recorded_native_profile import CONTROLS
        if (model.get('kind') != learner.KIND or model.get('label_semantics') != learner.LABEL
                or model.get('source_sha256') != producer_source or model.get('rules_sha256') != rules_sha256):
            raise ValueError('Compatible validated evening Ron model required')
        self.core, self.decider = core, decider
        self.model, self.learner = copy.deepcopy(model), learner
        self.controls = copy.deepcopy(CONTROLS)
        self.contract = dict(source_sha256=producer_source, rules_sha256=rules_sha256)
        self.lock, self.hands = threading.RLock(), OrderedDict()

    def __call__(self, body):
        response = self.core(body)
        try:
            return self.enrich(body, response)
        except (ValueError, TypeError, KeyError):
            return self.status(response, 'unavailable', '胡／过收益状态尚未完成核验。')

    @staticmethod
    def status(response, code, message):
        result = copy.deepcopy(response)
        result.setdefault('analysis', {})['win_cash_status'] = dict(
            enabled=False, reason_code=code, message=message, human_confirmation_required=True)
        return result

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
                return self.status(response, 'later_offer', '本模型只比较本局首次接炮机会，当前采用原生建议。')
            if response.get('action_type') != 'hu':
                # An ambiguous observed win offer cannot silently become a
                # later "first" offer after a human has already passed it.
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
            identity = [state.get('hand'), state.get('melds'), state.get('river'),
                        state.get('discards'), tile, state.get('pending_source'), state.get('pending_kind')]
            token = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
            if entry['offer'] is not None and entry['offer'] != token:
                entry['finished'] = True
                return self.status(response, 'later_offer', '本模型只比较本局首次接炮机会，当前采用原生建议。')
            entry['offer'] = token
            if not controls_match(body, self.controls):
                return self.status(response, 'configuration_mismatch', '当前策略设置或房规与收益模型不同，采用原生建议。')
            projected = copy.deepcopy(state)
            suit, rank = self.decider.engine_to_tile(tile)
            projected.update(current_tile=dict(suit=suit, rank=rank), pending_tile=dict(suit=suit, rank=rank),
                             passed_win_rule='higher_until_draw', response_semantics=RESPONSE_SEMANTICS)
            observation = dict(state=_canonical_state(dict(state=projected)),
                               available=['hu', 'guo'], room=body.get('room'))
            budget = self.learner.context.public_budget(observation)
            delta = self.learner.predict(self.model, budget, **self.contract)
            suggestion = 'guo' if delta > 0 else 'hu'
            result = copy.deepcopy(response)
            analysis = result.setdefault('analysis', {})
            analysis['win_cash_advice'] = dict(
                applicable=True, suggested_action=dict(type=suggestion),
                predicted_future_cash_delta=delta, public_features=budget,
                probability_calibrated=False, cash_estimate_is_simulated=True,
                human_confirmation_required=True, execution_authorized=False,
                source=self.contract['source_sha256'], room=str(body.get('room')))
            analysis['win_cash_status'] = dict(enabled=True, reason_code='advice_ready',
                                               human_confirmation_required=True,
                                               message='今晚房规的胡／过收益建议已匹配。')
            choice = '考虑过，当前仍可确认胡' if suggestion == 'guo' else '接当前这张胡牌'
            text = f'终局模拟建议{choice}。继续打相对现在胡的净分差估计 {delta:+.2f}。'
            text += '\n胡／过由你确认。点过同时放弃本次胡、碰、杠，加番后可再接炮。'
            analysis['explanation'] = text + '\n\n' + str(analysis.get('explanation') or '')
            return result

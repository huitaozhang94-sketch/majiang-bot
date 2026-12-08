"""Versioned manual cash advice with explicit applicability diagnostics."""
import copy
import hashlib
import json
from collections import Counter

from live_advice.adapter import ManualCashAdvice as FrozenManualCashAdvice
from training import confirmed_ron_budget as B
from training.net_environment import NATIVE_OPTIONS
import room_rules as RR


class ManualCashAdvice(FrozenManualCashAdvice):
    def __init__(self, core, model, expected_source, decider):
        super().__init__(core, model, expected_source, decider)
        if RR.fingerprint(NATIVE_OPTIONS) != RR.RULES_SHA256:
            raise ValueError('Reference room options do not match the evaluated model')
        self.status_counts = Counter()
        self.last_status = None

    def __call__(self, body):
        response = self.core(body)
        try:
            return self.enrich(body, response)
        except Exception:
            return self._annotate(body, response, 'input_unavailable',
                                  '胡／过收益建议暂不可用，当前状态未完成校验。')

    def _annotate(self, body, response, code, message, differences=None):
        result = copy.deepcopy(response)
        status = {
            'enabled': code == 'advice_ready',
            'reason_code': code,
            'message': message,
            'observed_room': str(body.get('room') or ''),
            'reference_profile': RR.PROFILE,
            'differences': differences or {},
            'human_confirmation_required': True,
        }
        analysis = result.setdefault('analysis', {})
        analysis['win_cash_status'] = status
        if code != 'advice_ready':
            analysis.pop('win_cash_advice', None)
            analysis['explanation'] = message + '\n\n' + str(analysis.get('explanation') or '')
        with self.lock:
            if body.get('diagnostic') is not True:
                self.status_counts[code] += 1
                self.last_status = copy.deepcopy(status)
        return result

    def status_snapshot(self):
        with self.lock:
            return {'request_counts': dict(self.status_counts),
                    'last_real_request': copy.deepcopy(self.last_status)}

    def enrich(self, body, response):
        state = body.get('state') or {}
        plan = body.get('manual_plan') or {}
        options = state.get('room_options') or {}
        differences = {
            'rules': {key: {'expected': NATIVE_OPTIONS.get(key), 'actual': options.get(key)}
                      for key in sorted(set(options) | set(NATIVE_OPTIONS))
                      if options.get(key) != NATIVE_OPTIONS.get(key)},
            'controls': {key: {'expected': value, 'actual': body.get(key)}
                         for key, value in B.P.CONTROLS.items()
                         if key not in ('manual_plan', 'coop_huanpai')
                         and (type(body.get(key)) is not type(value) or body.get(key) != value)},
        }
        projected = copy.deepcopy(body)
        rules_match = RR.fingerprint(options) == RR.RULES_SHA256
        if rules_match:
            # The trained feature extractor binds Qingdui scoring by this old
            # room ID. Only the feature projection uses it. The native core,
            # request log and observed_room retain the actual request's room.
            projected['room'] = '178644'
        if type(body.get('coop_huanpai')) is bool:
            # Exchange has ended at a Ron offer. This flag has no continuation
            # policy effect and must not suppress an otherwise matching model.
            projected['coop_huanpai'] = B.P.CONTROLS['coop_huanpai']
        else:
            differences['controls']['coop_huanpai'] = {
                'expected': 'boolean', 'actual': body.get('coop_huanpai')}

        if response.get('action_type') == 'hu':
            hand = self.decider.hand_from_state(state)
            menu = {'guo' if x == 'pass' else 'hu' if x == 'tang' else x
                    for x in body.get('available') or []}
            tile, _ = self.decider._offered_tile(state, menu, hand, len(state.get('melds') or []))
            current = self.decider.tile_to_engine(state.get('current_tile'))
            if tile is not None and (current is None or current == tile):
                suit, rank = self.decider.engine_to_tile(tile)
                offered = {'suit': suit, 'rank': rank}
                projected['state']['current_tile'] = offered
                projected['state']['pending_tile'] = copy.deepcopy(offered)

        # Reuse the evaluated first-offer, session, legality and manual-consent
        # checks, including invalidation when a user changes route generation.
        result = super().enrich(projected, response)
        if not rules_match:
            names = list(differences['rules'])
            label = '查花猪限制' if names == ['byChaHuaZhuXianZhi'] else '、'.join(names[:3])
            return self._annotate(body, response, 'rule_mismatch',
                                  '胡／过收益模型待适配，房规差异为' + label + '。', differences)
        if body.get('manual_hu') is not True:
            return self._annotate(body, response, 'manual_confirmation_disabled',
                                  '胡／过收益辅助需要开启人工确认胡牌。', differences)
        if plan.get('mode') != 'auto' or plan.get('suit') is not None:
            return self._annotate(body, response, 'manual_plan',
                                  '当前使用人工指定牌型，胡／过按该路线提供原建议。', differences)
        if differences['controls']:
            label = '追大档位' if 'big_hand' in differences['controls'] else '策略设置'
            return self._annotate(body, response, 'controls_mismatch',
                                  '胡／过收益模型待适配，当前' + label + '与已验证续局不同。', differences)
        if 'win_cash_advice' in (result.get('analysis') or {}):
            advice = result['analysis']['win_cash_advice']
            advice['observed_room'] = str(body.get('room') or '')
            advice['reference_profile'] = RR.PROFILE
            advice['evidence'] = '两批独立128局合计改善17分，模型总体净分仍为负；实战收益待验证'
            return self._annotate(body, result, 'advice_ready',
                                  '胡／过收益辅助已生效，胡／过由您确认。', differences)

        scope, generation, seat = plan.get('scope_id'), plan.get('generation'), state.get('my_index')
        if not isinstance(scope, str) or not scope or type(generation) is not int or type(seat) is not int or seat not in range(4):
            return self._annotate(body, result, 'missing_session',
                                  '胡／过收益建议等待完整的本局标识和座位。', differences)
        key = hashlib.sha256(json.dumps([body.get('device_id'), scope, seat,
                                        bool(body.get('diagnostic'))]).encode()).hexdigest()
        with self.lock:
            entry = copy.deepcopy(self.hands.get(key))
        if not entry or not entry['started']:
            return self._annotate(body, result, 'awaiting_opening',
                                  '胡／过收益建议等待下一局开局记录，以确认首次胡牌机会。', differences)
        if entry['finished']:
            return self._annotate(body, result, 'finished_hand',
                                  '本局收益辅助已结束，本模型覆盖固定路线下首次接炮机会。', differences)
        if response.get('action_type') == 'zimo':
            return self._annotate(body, result, 'selfdraw_outside_model',
                                  '当前为自摸机会，收益模型已验证范围为接炮胡／过。', differences)
        if response.get('action_type') != 'hu':
            return self._annotate(body, result, 'ready_for_offer',
                                  '胡／过收益辅助已就绪，等待首次合法接炮机会。', differences)
        return self._annotate(body, result, 'input_unavailable',
                              '胡／过收益建议暂不可用，来牌、菜单或公开库存尚未通过校验。', differences)

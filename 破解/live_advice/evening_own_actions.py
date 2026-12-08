"""Own-turn cash-model integration, including the native Kong/pass transition.

The release loader supplies a separately validated immutable model. This module
has no startup installation hook and never sends input to a game window.
"""
from collections import Counter, OrderedDict
import copy
import hashlib
import json
import threading


def controls_match(body, expected_controls):
    from live_advice.evening_room_scoring import RULES_SHA256, VERSION
    import room_rules as rules
    state, plan = body.get('state') or {}, body.get('manual_plan') or {}
    if getattr(rules, 'version', None) != VERSION or rules.fingerprint(state.get('room_options') or {}) != RULES_SHA256:
        return False
    if plan.get('mode') != 'auto' or plan.get('suit') is not None:
        return False
    for key, expected in expected_controls.items():
        if key == 'manual_plan':
            continue
        value = body.get(key)
        if key == 'coop_huanpai':
            if type(value) is not bool:
                return False
        elif type(value) is not type(expected) or value != expected:
            return False
    return True


class OwnTurnCashAdvice:
    def __init__(self, core, model, decider, producer_source):
        from training import evening_action_features as features, evening_action_model as learner
        from training.recorded_native_profile import CONTROLS
        learner._coefficients(model)
        if model.get('training_provenance', {}).get('collector_source_sha256') != producer_source:
            raise ValueError('Own-turn model producer differs from its validated release')
        self.core, self.decider = core, decider
        self.features, self.learner = features, learner
        self.model, self.controls = copy.deepcopy(model), copy.deepcopy(CONTROLS)
        self.lock = threading.RLock()
        self.pending = OrderedDict()

    def __call__(self, body):
        original = self.core(body)
        try:
            return self.enrich(body, original)
        except (ValueError, TypeError, KeyError):
            return self.annotate(original, 'unavailable', '当前公开状态不足，采用原生建议。')

    @staticmethod
    def annotate(response, status, message, **metadata):
        result = copy.deepcopy(response)
        result.setdefault('analysis', {})['own_turn_cash_status'] = dict(status=status, message=message, **metadata)
        return result

    def compatible(self, body):
        return controls_match(body, self.controls)

    @staticmethod
    def session_key(body):
        plan, state = body.get('manual_plan') or {}, body['state']
        scope, generation, seat = plan.get('scope_id'), plan.get('generation'), state.get('my_index')
        if (not isinstance(scope, str) or not scope or type(generation) is not int
                or type(seat) is not int or seat not in range(4)):
            raise ValueError('Native hand scope and generation required')
        return (str(body.get('device_id')), scope, generation, seat, body.get('diagnostic') is True)

    @staticmethod
    def physical_key(state):
        # Passing an own-turn Kong prompt may clear button/draw metadata.
        # The hand, exposed inventory, wall, active seats and hand identity
        # must stay identical before its reserved discard can be consumed.
        names = ('hand', 'melds', 'meld_kinds', 'opponent_melds', 'opponent_meld_kinds',
                 'discards', 'river', 'remaining_tiles', 'my_index', 'dingque_suit',
                 'dingque_suits', 'won_players', 'round_number', 'room_number', 'room_options')
        value = {key: state.get(key) for key in names}
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def pool(self, observation):
        state, _ = self.features.A.public_state(observation)
        _, tile_code = self.features.A.helpers()
        hand = [tile_code(tile) for tile in state['hand']]
        melds = state['melds']
        if state.get('is_my_turn') is not True or len(hand) + 3 * len(melds) != 14:
            raise ValueError('Complete authoritative own turn required')
        forced = {tile for tile in hand if tile // 9 == state['dingque_suit']}
        if not forced and self.decider.E.is_hu(hand, len(melds)):
            raise ValueError('A winning hand belongs to human win confirmation')
        choices = [dict(type='discard', tile=tile) for tile in sorted(forced or set(hand))]
        if forced or state['remaining_tiles'] <= 0:
            return choices
        counts = Counter(hand)
        kongs = [dict(type='gang', tile=tile, kind='an') for tile in sorted(counts) if counts[tile] == 4]
        for meld in melds:
            tiles = [tile_code(tile) for tile in meld['tiles']]
            if len(tiles) == 3 and len(set(tiles)) == 1 and tiles[0] in hand:
                kongs.append(dict(type='gang', tile=tiles[0], kind='bu'))
        if kongs and type(state.get('has_drawn')) is not bool:
            raise ValueError('Unknown own-draw phase at a possible Kong')
        return choices + kongs if state.get('has_drawn') is True else choices

    def rank(self, observation, legal, baseline):
        vectors = [self.features.features(observation, action) for action in legal]
        baseline_index = legal.index(baseline)
        scores = self.learner.predict_pool(self.model, vectors, baseline_index=baseline_index)
        best = max(range(len(legal)), key=scores.__getitem__)
        chosen = legal[best] if scores[best] > 1e-10 else baseline
        return copy.deepcopy(chosen), scores

    def response(self, body, original, action, **metadata):
        import room_rules as rules
        state = rules.bind(body)['state']
        if action['type'] == 'discard':
            result = self.decider._discard_resp(action['tile'], self.decider.hand_from_state(state),
                                                self.decider.meld_k_from_state(state), state=state)
        else:
            result = dict(action_type=action['type'], decider='evening_cash_model', analysis={})
            if 'tile' in action:
                result['tile_label'] = self.decider.label_of(action['tile'])
            if action.get('kind'):
                result['gang_kind'] = action['kind']
        result['reason'] = '比较完整终局模拟净分，包括杠分、退税、对手先胡和点炮支出'
        old_analysis = original.get('analysis') or {}
        analysis = result.setdefault('analysis', {})
        for key in ('manual_plan', 'rl'):
            if key in old_analysis:
                analysis[key] = copy.deepcopy(old_analysis[key])
        if 'big_hand_policy' in old_analysis:
            analysis['big_hand_policy'] = dict(old_analysis['big_hand_policy'], changed=False,
                                               reason='当前动作由完整终局净分模型比较。')
        analysis['wait_inventory'] = self.decider.WI.describe(body, result)
        analysis['chance_analysis'] = self.decider.CH.describe_chances(body, result) or {'unavailable': True}
        analysis['own_turn_cash_status'] = dict(status='active', message=result['reason'],
                                                cash_estimate_is_simulated=True, **metadata)
        chosen = metadata.get('selected_action', action)
        label = self.decider.A.human(self.decider.label_of(chosen.get('tile')))
        if metadata.get('phase') == 'native_pass_before_discard':
            text = '先过本次杠牌询问，再打' + label + '。'
        elif chosen['type'] == 'gang':
            text = {'an': '选择暗杠', 'bu': '选择补杠'}[chosen['kind']] + label + '。'
        else:
            text = '选择打' + label + '。'
        scores, legal = metadata.get('relative_cash_scores'), metadata.get('legal_actions')
        if isinstance(scores, list) and isinstance(legal, list):
            text += f'相对原生候选的完整终局模拟净分差估计 {scores[legal.index(chosen)]:+.2f}。'
        analysis['explanation'] = text + '\n' + self.decider.A.describe(body, result)
        return result

    def enrich(self, body, original):
        from training.runner import map_live_action
        state = body.get('state') or {}
        menu = {'guo' if action == 'pass' else action for action in body.get('available') or []}
        if not self.compatible(body):
            return self.annotate(original, 'configuration_mismatch', '当前设置或房规与收益模型不同。')
        key = self.session_key(body)
        if (state.get('game_over') or state.get('is_my_turn') is not True
                or original.get('action_type') in ('hu', 'zimo', 'tang')
                or menu & {'hu', 'zimo', 'tang'}):
            with self.lock:
                self.pending.pop(key, None)
            return original
        if menu not in ({'discard'}, {'discard', 'gang'}, {'gang', 'guo'}, {'discard', 'gang', 'guo'}):
            return original
        physical = self.physical_key(state)
        with self.lock:
            reserved = self.pending.get(key)
            if reserved and reserved['physical'] != physical:
                self.pending.pop(key, None)
                reserved = None
            if reserved and 'discard' in menu:
                hand = self.decider.hand_from_state(state)
                if reserved['action']['tile'] not in hand:
                    raise ValueError('Reserved post-pass discard is absent')
                return self.response(body, original, reserved['action'],
                                     **dict(reserved['metadata'], phase='after_native_pass'))
            if reserved:
                return self.response(body, original, {'type': 'guo'},
                                     **dict(reserved['metadata'], phase='native_pass_before_discard'))
            observation = copy.deepcopy(body)
            logical_state = observation['state']
            for name in ('pending_tile', 'current_tile', 'pending_source', 'pending_kind'):
                logical_state[name] = None
            legal = self.pool(observation)
            has_kong = any(action['type'] == 'gang' for action in legal)
            if ('gang' in menu) != has_kong:
                raise ValueError('Native menu does not expose the complete public action pool')
            observation['available'] = ['discard', 'gang'] if has_kong else ['discard']
            logical_state['pending_actions'] = list(observation['available'])
            normalized = self.core(observation)
            baseline = map_live_action(normalized, legal)
            chosen, scores = self.rank(observation, legal, baseline)
            metadata = dict(phase='own_turn', selected_action=chosen, baseline_action=baseline,
                            legal_actions=legal, relative_cash_scores=scores)
            if 'discard' not in menu and chosen['type'] == 'discard':
                self.pending[key] = dict(physical=physical, action=chosen, metadata=copy.deepcopy(metadata))
                self.pending.move_to_end(key)
                if len(self.pending) > 256:
                    self.pending.popitem(last=False)
                return self.response(body, original, {'type': 'guo'}, **dict(metadata, phase='native_pass_before_discard'))
            if chosen == baseline and menu == set(observation['available']):
                return self.annotate(original, 'active', '完整终局净分比较后采用原生选择。', **metadata)
            return self.response(body, original, chosen, **metadata)

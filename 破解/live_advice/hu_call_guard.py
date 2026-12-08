"""Protect manual Hu when a matching claim menu may have lost its Hu button."""
from collections import Counter, OrderedDict
from threading import RLock

from live_advice.ron_outcome_advice import _hand_key
from srv.tile_state import tile_code


VERSION = 'manual-hu-call-guard-v1'
WIN = {'hu', 'tang', 'zimo'}
CLAIM = {'peng', 'gang'}


class ClaimGuard:
    def __init__(self):
        self.lock = RLock()
        self.offers = OrderedDict()

    def prepare(self, body, decider):
        state = body.get('state')
        if (body.get('ruleset') != 'sichuan' or not isinstance(state, dict)
                or state.get('game_over') or state.get('my_index') in (state.get('won_players') or [])):
            return body, None
        hand = decider.hand_from_state(state)
        melds = state.get('melds') or []
        river = state.get('river') or []
        visible_menu = set(body.get('available') or [])
        menu = visible_menu.copy()
        for name in ('pending_actions','pending','actions'):
            menu.update(state[name] if isinstance(state.get(name), (list,tuple)) else ())
        plan = body.get('manual_plan') or {}
        key = _hand_key(body, state) if isinstance(plan, dict) else None
        if state.get('is_my_turn') is False and menu & CLAIM and len(hand) + 3 * len(melds) == 13:
            offer, _ = decider._offered_tile(state, menu, hand, len(melds))
            if offer is None:
                return body, None
            if key is not None and 'peng' in menu and hand.count(offer) >= 2 and river and tile_code(river[-1]) == offer:
                with self.lock:
                    self.offers[key] = (Counter(hand), melds, river, offer)
                    self.offers.move_to_end(key)
                    if len(self.offers) > 256:
                        self.offers.popitem(last=False)
            if (body.get('manual_hu') is True and visible_menu & CLAIM and not menu & WIN
                    and decider._hu_suits_ok(hand, state, offer)
                    and decider.E.is_hu([*hand, offer], len(melds))):
                tile = decider.A.human(decider.label_of(offer))
                reason = f'{tile}能组成胡牌，当前按钮未识别到胡。已暂停自动碰、杠和过，请查看牌桌。'
                return body, dict(action_type='wait', decider='local', reason=reason,
                                  analysis=dict(explanation=reason, possible_hu_claim=True))
        if (key is not None and visible_menu == {'discard'} and state.get('is_my_turn') is True
                and state.get('has_drawn') is not True and state.get('drawn_tile') is None):
            with self.lock:
                prior = self.offers.get(key)
            if prior is not None:
                old_hand, old_melds, old_river, offer = prior
                last = melds[-1] if melds else {}
                source = last.get('from_who')
                history = (state.get('discards') or {}).get(str(source), [])
                if (melds[:-1] == old_melds and river == old_river[:-1]
                        and last.get('type') in ('peng','pong','碰')
                        and list(map(tile_code,last.get('tiles') or [])) == [offer]*3
                        and type(source) is int and source != state.get('my_index')
                        and history and tile_code(history[-1]) == offer
                        and Counter(hand) == old_hand - Counter({offer: 2})):
                    return dict(body, state=dict(state, has_drawn=False)), None
        return body, None

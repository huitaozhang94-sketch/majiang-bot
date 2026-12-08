"""Read-only comparison when two legal declared lacks have the same tile count."""

from collections import Counter
from functools import lru_cache

from srv.tile_state import tile_code
from training.opening_search import choose_lack


SUITS = '万筒条'
ACTIONS = ('dingquewan', 'dingquetong', 'dingquetiao')


@lru_cache(maxsize=128)
def project(hand, original):
    counts = tuple(sum(tile // 9 == suit for tile in hand) for suit in range(3))
    lowest = min(counts)
    choices = [suit for suit in range(3) if counts[suit] == lowest]
    if len(choices) < 2 or original not in choices:
        return None
    result = choose_lack(list(hand), None, samples=48)
    scores = {option['suit']: option for option in result['candidates']}
    best = min(choices, key=lambda suit: (scores[suit]['cost_score'], suit))
    improvement = scores[original]['cost_score'] - scores[best]['cost_score']
    if improvement < .35:
        return None
    return best, lowest, scores[original], scores[best]


def annotate(body, response):
    """Keep all executable fields from the incumbent response."""
    state = body.get('state')
    menu = set(body.get('available') or ())
    original = response.get('suit')
    if (body.get('ruleset') != 'sichuan' or not isinstance(state, dict)
            or not (menu == {'dingque'} or menu == set(ACTIONS))
            or type(original) is not int or original not in range(3)
            or response.get('action_type') != ACTIONS[original]
            or state.get('game_over') or state.get('won_players') or state.get('melds')
            or state.get('river') or state.get('dingque_suit') in range(3)):
        return response
    raw = state.get('hand')
    if not isinstance(raw, list) or len(raw) not in (13, 14):
        return response
    hand = [tile_code(card) for card in raw]
    if None in hand or max(Counter(hand).values()) > 4:
        return response
    choice = project(tuple(sorted(hand)), original)
    if choice is None:
        return response
    suit, count, native, other = choice
    native_draws, other_draws = native['mean_clearing_turns'], other['mean_clearing_turns']
    native_shanten, other_shanten = native['mean_after_shanten'], other['mean_after_shanten']
    text = (f'定缺对照｜缺{SUITS[original]}、缺{SUITS[suit]}都需清{count}张。'
            f'按48组未知牌试算，平均清缺摸数{native_draws:.2f}／{other_draws:.2f}，'
            f'清缺后向听{native_shanten:.2f}／{other_shanten:.2f}。'
            f'备选缺{SUITS[suit]}，自动仍缺{SUITS[original]}。')
    analysis = response.get('analysis') or {}
    summary = dict(mode='display_only', original=original, alternate=suit, shared_lack_count=count,
                   native_clearing_turns=native_draws, alternate_clearing_turns=other_draws,
                   native_after_shanten=native_shanten, alternate_after_shanten=other_shanten,
                   display_text=text)
    return dict(response, analysis=dict(analysis, dingque_tie_advice=summary,
                                        explanation=(text+'\n'+str(analysis.get('explanation') or ''))[:480]))

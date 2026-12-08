"""Explain immediate observed-room own-turn kong receipts before settlement."""

from collections import Counter

from live_advice.evening_room_scoring import RULES_SHA256 as EVENING
from srv.room_rules import RULES_SHA256 as EARLIER


def annotate(body, response, core):
    state = body.get('state')
    menu = set(body.get('available') or ())
    action = response.get('action_type')
    if (body.get('ruleset') != 'sichuan' or menu not in ({'gang','pass'}, {'gang','guo'})
            or action not in ('gang', 'guo') or not isinstance(state, dict)
            or state.get('is_my_turn') is not True or state.get('game_over')
            or type(state.get('remaining_tiles')) is not int or state['remaining_tiles'] < 1
            or core.RR.fingerprint(state.get('room_options') or {}) not in (EARLIER, EVENING)):
        return response
    seats, won = state.get('present_seats'), state.get('won_players')
    hero, lack = state.get('my_index'), state.get('dingque_suit')
    if (not isinstance(seats, list) or any(type(p) is not int for p in seats) or set(seats)!=set(range(4))
            or len(seats)!=4 or not isinstance(won, list) or type(hero) is not int or hero not in seats
            or any(type(p) is not int or p not in seats for p in won)
            or len(won)!=len(set(won)) or hero in won or type(lack) is not int or lack not in range(3)):
        return response
    payers = sorted(set(seats)-{hero, *won})
    if not payers:
        return response
    hand = core.hand_from_state(state)
    m = core.meld_k_from_state(state)
    if len(hand)+3*m != 14:
        return response
    held = Counter(hand)
    eligible = [(c,'an') for c,n in held.items() if n==4 and c//9 != lack]
    eligible.extend((c,'bu') for c in core._pung_codes(state) if held[c]==1 and c//9!=lack)
    if action == 'gang':
        eligible = [(c, kind) for c,kind in eligible
                    if core.label_of(c)==response.get('tile_label') and kind==response.get('gang_kind')]
    if len(eligible)!=1:
        return response
    code, kind = eligible[0]
    physical = core._kong_known_physical_counts(hand, state, code, kind)
    if physical is None or max(physical.values(), default=0)>4:
        return response
    per = 2 if kind=='an' else 1
    amount = len(payers)*per
    title = ('暗杠' if kind=='an' else '补杠') + core.A.human(core.label_of(code))
    text = (f'{title}若成立，当前{len(payers)}家各付{per}，可先收杠分{amount}倍底分。'
            + ('补杠可能被抢。' if kind=='bu' else '')
            + '随后可补摸，杠分仍受流局退税和杠后点炮的呼叫转移影响。')
    info = dict(kind=kind, tile_label=core.label_of(code), payers=payers, per_payer=per, total=amount,
                conditional=True, display_text=text)
    analysis = response.get('analysis') or {}
    return dict(response, analysis=dict(analysis, kong_settlement=info,
                                        explanation=(text+'\n'+str(analysis.get('explanation') or ''))[:480]))

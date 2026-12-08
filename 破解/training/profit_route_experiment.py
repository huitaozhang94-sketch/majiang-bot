"""Experimental public-board discard overlay. Terminal cash selects the risk profile."""
from collections import Counter
from math import exp


PROFILES = {
    'balanced': dict(route_weight=1.0, risk_price=.8, threshold=.16, extra_shanten=0),
    'ambitious': dict(route_weight=1.65, risk_price=.45, threshold=.12, extra_shanten=1),
}


def route_values(rest, state, stock, targets, prices):
    """Rank potential, in relative utility units; final settlement is scored by the room."""
    from engine.mj_engine import FAN_PATTERN
    from srv.tile_state import tile_code
    from training.fast_shanten import xiangting
    groups = state['melds']
    mk = len(groups)
    lack = state['dingque_suit']
    suited = [c for c in range(27) if c // 9 != lack]
    opts = state.get('room_options') or {}
    closed = all(g.get('kind', g.get('gang_kind')) == 'an' for g in groups)
    closed_bonus = 2 if closed and opts.get('byMenQingZhongZhang') else 1
    late = max(0., 30 - state['remaining_tiles']) / 30
    live_payers = 3 - len(state.get('won_players') or [])
    suppression = .65 + .45 * late + .14 * (3 - live_payers)
    held = Counter(rest)
    scores = {}
    def enter(name, cost, fan):
        if cost < 10:
            # Compare one-payer ron and multi-payer capped zimo without compounding
            # payout beyond the actual room cap. These are proxies, not net EV.
            face = (min(32, fan) + live_payers * min(32, fan * 2)) / (1 + live_payers)
            scores[name] = max(scores.get(name, 0.), face * exp(-suppression * cost))
    def cost_for(n, c):
        copies = max(0, n-held[c])
        return copies * prices[c] if copies <= stock[c] else 100.
    # A separate pair is needed in a triplet hand; four in hand can never
    # count toward both the eyes and one of the four triplets.
    triplet_cost = {c:cost_for(3,c) for c in suited}
    order = sorted(suited,key=triplet_cost.get)
    cost = min((cost_for(2,p) + sum(triplet_cost[c] for c in [c for c in order if c != p][:4-mk])
                for p in suited), default=100.)
    enter('对对胡', cost, 4 if opts.get('byDuiDuiHu2Fan') == 1 else FAN_PATTERN['对对胡'])
    if not mk:
        # Each tile type offers one or two pairs; second pair costs its two incremental copies.
        pairs = sorted(cost_for(n,c)-cost_for(n-2,c) for c in suited for n in (2,4)
                       if n <= held[c] + stock[c])
        if len(pairs) >= 7:
            enter('七对', sum(pairs[:7]), FAN_PATTERN['七对']*closed_bonus)
    meld_suits = {tile_code(g['tiles'][0])//9 for g in groups}
    for suit in range(3):
        if suit == lack or meld_suits - {suit}:
            continue
        kept = [c for c in rest if c//9==suit]
        dist = max(14-3*mk-len(kept), xiangting(kept,mk)+1)
        mean_price = sum(prices[suit*9:suit*9+9]) / 9
        enter('清一色', dist*mean_price, FAN_PATTERN['清一色']*closed_bonus)
    if opts.get('byMenQingZhongZhang') and not any(
            t['rank'] in (1,9) for g in groups for t in g['tiles']):
        kept = [c for c in rest if c//9 != lack and c%9 not in (0,8)]
        enter('中张', max(14-3*mk-len(kept), xiangting(kept,mk)+1), 2*closed_bonus)
    for name, templates, fan in targets:
        if templates:
            enter(name, min(sum(cost_for(n,c) for c,n in template) for template in templates),
                  fan*closed_bonus)
    return scores


def choose(body, native_response, profile):
    from srv.tile_state import tile_code, visible_counts
    import infer
    import strategy_value as S
    import manual_targets as MT
    from training.fast_shanten import xiangting
    from engine.mj_engine import FAN_PATTERN
    settings = PROFILES[profile]
    state = body['state']
    native_label = native_response.get('tile_label')
    if (body.get('ruleset') != 'sichuan' or body.get('available') != ['discard']
            or native_response.get('action_type') != 'discard' or state.get('is_my_turn') is not True
            or (body.get('manual_plan') or {}).get('mode','auto') != 'auto'
            or state.get('game_over') or state.get('remaining_tiles',0) <= 5):
        return native_label, {}
    hand = [tile_code(t) for t in state['hand']]
    lack = state.get('dingque_suit')
    mk = len(state.get('melds') or [])
    if type(lack) != int or lack not in range(3) or None in hand or len(hand)+3*mk!=14:
        return native_label, {}
    def label(c):
        return 'Tile(%s,%d)' % (('wan','tong','tiao')[c//9],c%9+1)
    legal = {c for c in hand if c//9 == lack} or set(hand)
    baseline = next((c for c in legal if label(c)==native_label),None)
    if baseline is None or len(legal)<2:
        return native_label, {}
    rests = {c:list(hand) for c in legal}
    for c in legal:
        rests[c].remove(c)
    shanten = {c:xiangting(r,mk) for c,r in rests.items()}
    # The existing ready policy models actual waits and right-to-hu. Keep it in charge.
    if min(shanten.values()) <= 0:
        return native_label, {}
    visible = visible_counts(state)
    stock = tuple(4-visible.get(c,0) for c in range(27))
    me=state['my_index']
    profiles = infer.infer_all(state,me)
    risk,_ = S.loss_pressure(state,me,sorted(legal),profiles)
    prices=[]
    for c,n in enumerate(stock):
        lacks=sum(p['dingque']==c//9 for p in profiles.values())
        likely=sum(p.get('main_conf',0) for p in profiles.values()
                   if p.get('main_suit')==c//9 and p.get('dingque')!=c//9)
        prices.append(1.04+.19*(4-n)/3+.12*likely-.12*lacks)
    opts = state.get('room_options') or {}
    h=Counter(hand);targets=[]
    def candidates(mode,suit,name):
        values = []
        for t in MT._templates(mode,suit,lack,mk):
            missing=sum(max(0,n-h[c]) for c,n in t)
            if missing<=3 and all(n<=h[c]+stock[c] for c,n in t):
                values.append(t)
        targets.append((name,values,FAN_PATTERN[name]))
    if opts.get('byYiTiaoLong') and mk<=1:
        for s in range(3):
            if s!=lack and len({c for c in hand if c//9==s})>=6:
                candidates('straight',s,'一条龙')
    if (opts.get('byYaoJiuJiangDui') and not any(g['tiles'][0]['rank'] not in (1,9) for g in state['melds'])
            and sum(c%9 in (0,1,2,6,7,8) and c//9!=lack for c in hand)>=len(hand)-3):
        candidates('terminals',None,'全幺九')
    rows={}
    for c,r in rests.items():
        if shanten[c]>shanten[baseline]+settings['extra_shanten']:
            continue
        values=route_values(r,state,stock,targets,prices)
        route=max(values,key=values.get,default=None)
        material=values.get(route,0.)
        score=settings['route_weight']*material-1.8*shanten[c]-settings['risk_price']*risk[c]
        rows[c]=dict(tile=label(c),route=route,material=material,shanten=shanten[c],risk=risk[c],score=score)
    base=rows[baseline]
    best=max(rows,key=lambda c:(rows[c]['score'],-shanten[c],c==baseline,-c))
    proposed=rows[best]
    changed=(proposed['score']>base['score']+settings['threshold'] and proposed['material']>base['material']+.05)
    return (label(best) if changed else native_label), dict(baseline=base,best=proposed,changed=changed)

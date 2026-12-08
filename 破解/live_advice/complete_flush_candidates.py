"""Include direct suit clearance in the existing public-window comparison.

This repairs candidate coverage; the window scores remain conditional public
inventory estimates, not calibrated probabilities or complete settlement EV.
The original automatic experiment sources remain byte-identical.
"""
import importlib.util
from pathlib import Path
from time import monotonic

PATH=Path(__file__).resolve().parents[1]/'srv/big_hand_strategy.py'
spec=importlib.util.spec_from_file_location('_complete_flush_big_hand',PATH)
BASE=importlib.util.module_from_spec(spec);spec.loader.exec_module(BASE)
ORIGINAL_ROUTES=BASE._routes
VERSION='direct-clearance-complete-flush-candidates-v1'
_settings=BASE._settings


def direct_paths(rest,meld_k,state,visible,suit,pool,deadline,C):
    import strategy_value as S
    paths=[]
    for draw in range(suit*9,suit*9+9):
        if monotonic()>=deadline:return None
        copies=max(0,4-visible.get(draw,0))
        if not copies:continue
        drawn=rest+[draw]
        if C.E.xiangting(drawn,meld_k)!=0:continue
        next_visible=dict(visible);next_visible[draw]=next_visible.get(draw,0)+1
        best={h:0. for h in BASE.WINDOWS};destinations=[]
        for discard in sorted(set(drawn)):
            if monotonic()>=deadline:return None
            after=list(drawn);after.remove(discard)
            if C.E.xiangting(after,meld_k)!=0:continue
            value=C.V.summary(after,meld_k,state,next_visible)
            if not value['waits']:continue
            windows={h:S.ready_value(value,pool-1,h-1) for h in BASE.WINDOWS}
            destinations.append(dict(discard=discard,windows=windows,waits=sorted(value['waits'])))
            for h in best:best[h]=max(best[h],windows[h])
        if destinations:paths.append(dict(draw=draw,copies=copies,windows=best,destinations=destinations))
    return None if monotonic()>=deadline else paths


def routes(hand,meld_k,state,visible,pool,baseline,deadline,C):
    result=ORIGINAL_ROUTES(hand,meld_k,state,visible,pool,baseline,deadline,C)
    if result is None:return None
    # A direct clearance exists only when the discard is the sole off-suit
    # tile. The ordinary baseline may itself be that discard.
    if len({code // 9 for code in hand}) != 2:
        return result
    for discard in sorted(set(hand)):
        if monotonic()>=deadline:return None
        if sum(code // 9 == discard // 9 for code in hand) != 1:
            continue
        rest=list(hand);rest.remove(discard)
        if C.E.xiangting(rest,meld_k)!=1 or not C.V.legal_suits(rest,state):continue
        suits={c//9 for c in rest}
        if len(suits)!=1:continue
        suit=next(iter(suits))
        if suit==state.get('dingque_suit'):continue
        if any(BASE.tile_code(t)//9!=suit for group in state.get('melds') or [] for t in group['tiles']):continue
        paths=direct_paths(rest,meld_k,state,visible,suit,pool,deadline,C)
        if paths is None:return None
        if not paths:continue
        continuations = []
        for path in paths:
            best = max(path['destinations'], key=lambda item: item['windows'][4])
            continuations.append(dict(draw=path['draw'], unseen=path['copies'],
                                      next_discard=best['discard'], waits=best['waits']))
        result.append(dict(code=discard,tile=C.label_of(discard),route='FLUSH',suit=suit,
            shanten=1,path_count=len(paths),first_draw_copies=sum(p['copies'] for p in paths),
            clearance='already_cleared', continuations=continuations,
            windows={h:sum(p['copies']/pool*p['windows'][h] for p in paths) for h in BASE.WINDOWS}))
        if len(result)>BASE.MAX_ROUTES:return None
    return None if monotonic()>=deadline else result


BASE._routes=routes


def apply_big_hand(body,response):
    result=BASE.apply_big_hand(body,response)
    analysis=result.get('analysis') or {};policy=analysis.get('big_hand_policy') or {}
    direct=[c for c in policy.get('candidates',[]) if c.get('clearance')=='already_cleared']
    if direct:
        policy['direct_clearance_compared']=True
    if direct and result.get('tile_label') not in {c['tile'] for c in direct}:
        import advice_text
        labels='、'.join(advice_text.human(c['tile']) for c in direct)
        reason=str(result.get('reason') or policy.get('reason') or '')
        reason+='；已比较直接清杂色方案'+labels+'，当前窗口与风险评分未选中它；这些评分尚非统一的结算净收益'
        result['reason']=reason;analysis['note']=reason
        if analysis.get('route')=='FLUSH':analysis['route_cn']='清一色候选（仍有杂色）'
    return result

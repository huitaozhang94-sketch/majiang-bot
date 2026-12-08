"""Explicit current-hand targets, using only held/public material and legal menus."""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from itertools import combinations, combinations_with_replacement
import re
from tile_state import confirmed_concealed_kong as _closed_group
from tile_state import tile_code, visible_counts

CONFIG={
 'dragon_pairs':('龙七对','pairs',False,True),
 'clear_pairs':('清七对','pairs',True,False),
 'clear_dragon_pairs':('清龙七对','pairs',True,True),
 'triplets':('对对胡','triplets',False,False),
 'clear_triplets':('清对','triplets',True,False),
 'gold_hook':('金钩钓','triplets',False,False),
 'clear_gold_hook':('清金钩钓','triplets',True,False),
 'jiang_triplets':('将对','triplets',False,False),
 'jiang_gold_hook':('将金钩钓','triplets',False,False),
 'jiang_pairs':('将七对','pairs',False,True),
 'straight':('一条龙','straight',True,False),
 'clear_straight':('清一条龙','straight',True,False),
 'terminals':('全幺九','terminals',False,False),
 'clear_terminals':('清幺九','terminals',True,False),
 'middle':('中张','ordinary',False,False),
 'closed':('门清','ordinary',False,False),
 'ka2':('卡二条','ka2',False,False)}

def valid_plan(plan):
    mode=plan['mode'];needs=CONFIG[mode][2]
    if needs and (type(plan.get('suit')) is not int or plan['suit'] not in range(3)):
        return '该人工路线必须指定万、筒或条'
    if not needs and plan.get('suit') is not None:return '该人工路线不接受指定花色'
    return None

def title(plan):
    name=CONFIG[plan['mode']][0]
    return name+('·'+('万','筒','条')[plan['suit']] if CONFIG[plan['mode']][2] else '')

def _allowed(mode,suit,lack):
    values={c for c in range(27) if c//9!=lack}
    if mode.startswith('clear_'):values={c for c in values if c//9==suit}
    if mode.startswith('jiang_'):values={c for c in values if c%9 in (1,4,7)}
    if mode=='middle':values={c for c in values if 1<=c%9<=7}
    return values

def obstruction(state,plan, *, opening=False):
    mode=plan['mode'];name,kind,needs,_=CONFIG[mode];groups=state.get('melds') or []
    options=state.get('room_options') or {}
    if options.get('byYiTiaoLong')==0 and kind=='straight':return '房间已明确关闭一条龙加番'
    if options.get('byYaoJiuJiangDui')==0 and (kind=='terminals' or mode.startswith('jiang_')):
        return '房间已明确关闭幺九和将对类加番'
    if options.get('byJinGouDiao')==0 and mode.endswith('gold_hook'):return '房间已明确关闭金钩钓加番'
    if mode in ('middle','closed') and options.get('byMenQingZhongZhang')==0:
        return '房间已明确关闭门清/中张加番'
    if mode=='ka2' and options.get('byKaErTiao')==0:return '房间已明确关闭卡二条加番'
    if opening:return None
    if kind=='pairs' and groups:return '已有碰杠副露，不能再完成'+name
    if kind=='straight' and len(groups)>1:return '已有两组以上副露，暗手不足以保留123、456、789三组顺子'
    if kind=='ka2' and len(groups)>3:return '副露过多，暗手不足以保留卡二条结构'
    if mode=='closed' and any(not _closed_group(m,state.get('my_index')) for m in groups):
        return '已有明碰、明杠或补杠，门清路线无法完成'
    lack=state.get('dingque_suit')
    if needs and plan['suit']==lack:return '指定目标花色已定缺，不能完成该路线'
    if kind=='ka2' and lack==2:return '已定缺条，不能完成卡二条'
    for m in groups:
        codes=[tile_code(t) for t in m['tiles']]
        if any(c not in _allowed(mode,plan.get('suit'),lack) for c in codes):return '已有副露不符合'+title(plan)+'的用牌范围'
        if kind=='terminals' and any(c%9 not in (0,8) for c in codes):return '已有非幺九碰杠，不能完成全幺九'
    return None

@lru_cache(maxsize=128)
def _templates(mode,suit,lack,mk):
    kind=CONFIG[mode][1];allowed=_allowed(mode,suit,lack)
    groups=[(c,c,c) for c in sorted(allowed)]
    groups += [(c,c+1,c+2) for c in sorted(allowed) if c%9<=6 and c+1 in allowed and c+2 in allowed]
    base=Counter();need=4-mk;pairs=sorted(allowed)
    if kind=='straight':
        if mk>1 or suit==lack:return ()
        base.update(range(suit*9,suit*9+9));need=1-mk
    elif kind=='ka2':
        if lack==2:return ()
        base.update((18,19,20,19,19));need=3-mk;pairs=[None]
    elif kind=='terminals':
        groups=[g for g in groups if (len(set(g))==1 and g[0]%9 in (0,8)) or g[0]%9 in (0,6) and len(set(g))==3]
        pairs=[c for c in pairs if c%9 in (0,8)]
    if need<0:return ()
    result=[]
    for combo in combinations_with_replacement(groups,need):
        counts=base.copy()
        for group in combo:counts.update(group)
        if any(n>4 for n in counts.values()):continue
        for pair in pairs:
            t=counts.copy()
            if pair is not None:t[pair]+=2
            if all(n<=4 for n in t.values()):result.append(tuple(sorted(t.items())))
    return tuple(result)

def _distance(hand,state,plan,C,opening=False):
    mode=plan['mode'];kind=CONFIG[mode][1];mk=len(state.get('melds') or [])
    held=Counter(hand);vis=visible_counts(state)
    cap={c:min(4,held[c]+max(0,4-vis.get(c,0))) for c in range(27)}
    if opening:cap={c:4 for c in range(27)}
    lacks=[state['dingque_suit']] if type(state.get('dingque_suit')) is int else list(range(3))
    best=None
    for lack in lacks:
        if CONFIG[mode][2] and plan['suit']==lack:continue
        allowed=_allowed(mode,plan.get('suit'),lack)
        if any(tile_code(t) not in allowed for m in state.get('melds') or [] for t in m['tiles']):continue
        if kind in ('pairs','triplets'):
            needed=7 if kind=='pairs' else 4-mk
            # DP retains maximum physical held material in a valid target.
            dp={(0,False):0}
            for c in sorted(allowed):
                nxt=dict(dp)
                for (n,flag),gain in dp.items():
                    if kind=='pairs':opts=[(2,1,False),(4,2,True)]
                    else:opts=[(3,1,flag)]
                    for copies,units,quad in opts:
                        if n+units<=needed and copies<=cap[c]:
                            key=(n+units,flag or quad) if kind=='pairs' else (n+units,flag)
                            nxt[key]=max(nxt.get(key,-1),gain+min(held[c],copies))
                    if kind=='triplets' and not flag and cap[c]>=2:
                        key=(n,True);nxt[key]=max(nxt.get(key,-1),gain+min(held[c],2))
                dp=nxt
            gains=[gain for (n,flag),gain in dp.items() if n==needed and (flag if kind=='triplets' or CONFIG[mode][3] else True)]
            if not gains:continue
            score=(14-3*mk-max(gains),C.E.xiangting(hand,mk))
        elif kind=='ordinary':
            kept=[c for c in hand if c in allowed]
            score=(len(hand)-len(kept),C.E.xiangting(kept,mk))
        else:
            gain=max((sum(min(held[c],n) for c,n in t) for t in _templates(mode,plan.get('suit'),lack,mk)
                if all(n<=cap[c] for c,n in t)),default=-1)
            if gain<0:continue
            score=(14-3*mk-gain,C.E.xiangting(hand,mk))
        best=score if best is None else min(best,score)
    return best

def _discard(hand,state,plan,C,finish,blocked,opening=False):
    import defense as D
    lack=state.get('dingque_suit');forced={c for c in hand if c//9==lack}
    choices=sorted(forced or set(hand));danger=D.danger_table(state,state.get('my_index',0),choices);ranked=[]
    for c in choices:
        rest=hand.copy();rest.remove(c);score=_distance(rest,state,plan,C,opening)
        if score is not None:ranked.append((score,danger.get(c,0.),c))
    if not ranked:return blocked({'action_type':'wait'},plan,'当前公开库存已无法支持指定目标，请调整人工路线')
    score,_,chosen=min(ranked)
    import manual_risk as MR
    chosen,risk=MR.guard(hand,state,chosen,{c:score for score,_,c in ranked},C,forced=bool(forced))
    score=next(score for score,_,c in ranked if c==chosen)
    r=C._discard_resp(chosen,hand,len(state.get('melds') or []),state=state,danger=danger)
    r['analysis']['manual_risk']=risk
    reason=('规则要求先打缺门；' if forced else '')+'人工指定'+title(plan)+'，保留目标结构并比较公开库存及弃牌风险'
    if risk.get('note'):reason+='；'+risk['note']
    if r['analysis'].get('shanten')==0 and not r['analysis'].get('waits'):
        reason+='；当前没有库存支持的活听，需后续摸牌调整听口'
        r['analysis']['manual_wait_warning']='当前结构已听但公开库存无活口，不能当作可胡张'
    r['reason']=reason;r['analysis'].update(route=plan['mode'].upper(),route_cn=title(plan),note=reason)
    if CONFIG[plan['mode']][1]=='pairs':r['analysis']['an_gang_candidates']=[]
    return finish(r,plan,reason=reason,target_comparison=list(score),basis='目标结构与公开库存比较，非成牌概率或番值保证')

def _opening(hand,state,menu,plan,response,C,finish,blocked):
    if state.get('melds'):return blocked(response,plan,'开局阶段已有副露，等待状态同步')
    if 'dingque' in menu or any(x.startswith('dingque') for x in menu):
        candidates=[]
        for suit,name in enumerate(('dingquewan','dingquetong','dingquetiao')):
            if 'dingque' not in menu and name not in menu:continue
            s=dict(state,dingque_suit=suit);kept=[c for c in hand if c//9!=suit]
            score=_distance(kept,s,plan,C,True)
            if score is not None:candidates.append((score,sum(c//9==suit for c in hand),suit))
        if not candidates:return blocked(response,plan,'当前定缺菜单不能保留指定目标，请调整打法')
        _,_,suit=min(candidates);reason='人工指定'+title(plan)+'，按保留目标结构选择定缺'
        return finish({'action_type':('dingquewan','dingquetong','dingquetiao')[suit],'suit':suit,'reason':reason,'decider':'local'},plan,reason=reason)
    choices=[]
    for suit in range(3):
        for combo in sorted(set(combinations([c for c in hand if c//9==suit],3))):
            rest=hand.copy()
            for c in combo:rest.remove(c)
            score=_distance(rest,state,plan,C,True)
            if score is not None:
                counts=Counter(hand);kept=Counter(rest)
                pair_cost=(sum(n>=2 and kept[c]==1 for c,n in counts.items()),-sum(n//2 for n in kept.values()))
                choices.append(((score,pair_cost),combo))
    if not choices:return blocked(response,plan,'没有同门三张或目标结构不可保留，等待人工调整')
    _,combo=min(choices);reason='人工指定'+title(plan)+'，比较同门换三张后保留的目标结构；不假设将收到哪些牌'
    return finish({'action_type':'huanpai','huanpai_tiles':[C.label_of(c) for c in combo],'tile_label':C.label_of(combo[0]),'reason':reason,'decider':'local'},plan,reason=reason)

def apply(body,response,state,hand,menu,plan,C,finish,blocked):
    mode=plan['mode'];kind=CONFIG[mode][1];opening='huanpai' in menu or any(x.startswith('dingque') for x in menu)
    error=obstruction(state,plan,opening=opening)
    if error:return blocked(response,plan,error+'；请调整人工路线')
    if response.get('action_type') in ('hu','zimo'):return finish(response,plan,reason='当前可合法胡牌，保留建议供人工确认；人工目标不自动拒胡')
    if response.get('action_type')=='wait':return finish(response,plan,reason=response.get('reason') or '等待状态同步')
    if opening:return _opening(hand,state,menu,plan,response,C,finish,blocked)
    if ('discard' in menu and state.get('is_my_turn') is not False and len(hand)+3*len(state.get('melds') or [])==14):
        # Preserve validated native kongs only if the manual target survives.
        if response.get('action_type')=='gang' and kind!='pairs':
            match=re.fullmatch(r'Tile\((wan|tong|tiao),([1-9])\)',str(response.get('tile_label')))
            code=tile_code({'suit':match[1],'rank':int(match[2])}) if match else None
            k=response.get('gang_kind')
            if code in hand and k in ('an','bu'):
                after,mk,s=C.V.kong_state(hand,len(state.get('melds') or []),code,k,state)
                if not obstruction(s,plan) and _distance(after,s,plan,C) is not None:return finish(response,plan,reason='人工目标保留，采用已校验的补杠/暗杠建议')
        return _discard(hand,state,plan,C,finish,blocked)
    if (response.get('action_type')=='gang' and 'gang' in menu and state.get('is_my_turn') is False
            and kind!='pairs' and mode!='closed'):
        code,source=C._offered_tile(state,menu,hand,len(state.get('melds') or []))
        if code is not None and response.get('gang_kind')=='ming' and response.get('tile_label')==C.label_of(code):
            original=list(hand)
            if len(original)+3*len(state.get('melds') or [])==14 and code in original:original.remove(code)
            if len(original)+3*len(state.get('melds') or [])==13 and original.count(code)>=3:
                after,mk,s=C.V.kong_state(original,len(state.get('melds') or []),code,'ming',state)
                if not obstruction(s,plan) and _distance(after,s,plan,C) is not None:return finish(response,plan,reason='已校验明杠保留人工目标，采用原生杠牌建议')
    if kind!='pairs' and mode!='closed' and 'peng' in menu and state.get('is_my_turn') is False:
        code,source=C._offered_tile(state,menu,hand,len(state.get('melds') or []));original=list(hand)
        if len(original)+3*len(state.get('melds') or [])==14 and code in original:original.remove(code)
        if code is not None and len(original)+3*len(state.get('melds') or [])==13 and original.count(code)>=2 and code//9!=state.get('dingque_suit'):
            after,s=C.V.pung_state(original,code,state);s['is_my_turn']=True
            if not obstruction(s,plan):
                r=_discard(after,s,plan,C,finish,blocked)
                before=_distance(original,state,plan,C)
                if r.get('action_type')=='discard' and before is not None and tuple(r['analysis']['manual_plan']['target_comparison'])<=before:
                    reason='人工指定'+title(plan)+'，碰后仍可完成目标并取得一次合法弃牌机会'
                    return finish({'action_type':'peng','tile_label':C.label_of(code),'offer_source':source,'reason':reason,'decider':'local'},plan,reason=reason)
    if menu.intersection({'guo','pass'}):return finish({'action_type':'guo','decider':'local','reason':'人工指定'+title(plan)+'，本次碰杠不符合目标，等待后续机会'},plan,reason='本次碰杠不符合目标')
    return blocked(response,plan,'当前没有符合人工目标的合法动作，等待状态同步或人工调整')

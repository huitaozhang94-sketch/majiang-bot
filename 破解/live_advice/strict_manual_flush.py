"""Explicit flush clearance, isolated from immutable automatic experiments."""
import hashlib
import importlib.util
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/'srv/manual_strategy.py'
SOURCE_SHA256=hashlib.sha256(PATH.read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location('_live_strict_manual_strategy',PATH)
BASE=importlib.util.module_from_spec(spec);spec.loader.exec_module(BASE)
MT = BASE.MT
_label_code = BASE._label_code
ORIGINAL_DISCARD=BASE._discard
VERSION='explicit-flush-side-clearance-v1'


def _discard(hand,state,plan,C):
    if plan['mode']!='flush':return ORIGINAL_DISCARD(hand,state,plan,C)
    import defense as D
    import manual_risk as MR
    target=plan['suit'];mk=len(state.get('melds') or [])
    lack=BASE._lack(state)
    forced={c for c in hand if c//9==lack}
    side={c for c in hand if c//9!=target}
    allowed=sorted(forced or side or set(hand))
    visible=BASE.visible_counts(state)
    danger=D.danger_table(state,state.get('my_index',0),candidates=allowed)
    ranked={};details={}
    for code in allowed:
        rest=list(hand);rest.remove(code)
        kept=[c for c in rest if c//9==target];xt=C.E.xiangting(kept,mk)
        improving=sum(max(0,4-visible.get(draw,0)) for draw in range(target*9,target*9+9)
            if visible.get(draw,0)<4 and C.E.xiangting(kept+[draw],mk)<xt)
        ranked[code]=(sum(c//9!=target for c in rest),xt,-improving,
            C.E.xiangting(rest,mk),danger.get(code,0),code)
        details[code]=dict(side_tiles=ranked[code][0],target_structure_shanten=xt,
            target_improving_copies=improving)
    chosen=min(allowed,key=ranked.__getitem__)
    chosen,risk=MR.guard(hand,state,chosen,ranked,C,forced=bool(forced))
    if chosen not in allowed:raise ValueError('Risk guard crossed explicit flush clearance')
    risk['route_constraint']='explicit_flush_side_clearance'
    risk['allowed_tiles']=[C.label_of(c) for c in allowed]
    reason=('定缺强制先打%s；'%BASE._SUITS[lack] if forced else '')
    reason+='人工指定清一色·'+BASE._SUITS[target]+'，清杂色优先；防守仅在当前路线允许的弃牌中比较'
    if risk.get('note'):reason+='；'+risk['note']
    if risk.get('threat',0)>=.6:
        reason+='；当前风险较高，如需放弃清一色请手动切回自动或接管'
    result=C._discard_resp(chosen,hand,mk,state=state,danger=danger)
    result['reason']=reason
    result['analysis'].update(manual_risk=risk,route='FLUSH',route_cn='清一色·'+BASE._SUITS[target],note=reason)
    return BASE._finish(result,plan,reason=reason,**details[chosen])


BASE._discard=_discard
apply_manual_plan=BASE.apply_manual_plan

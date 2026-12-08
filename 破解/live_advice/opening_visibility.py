"""Bind opening lack information to what the current table has revealed."""
from collections import OrderedDict
from threading import RLock

from live_advice.ron_outcome_advice import _hand_key

OPEN = {"huanpai", "dingque", "dingquewan", "dingquetong", "dingquetiao"}
SUITS = "万筒条"


def _suits(state):
    source = state.get("dingque_suits")
    if not isinstance(source,(dict,list)):
        return {}
    items = source.items() if isinstance(source,dict) else enumerate(source)
    return {str(p):v for p,v in items if str(p) in ("0","1","2","3") and type(v) is int and v in range(3)}


def _menu(body, state):
    for source in (body.get("available"), state.get("pending_actions"), state.get("pending"), state.get("actions")):
        if isinstance(source,(list,tuple)) and source and all(isinstance(a,str) and a in OPEN for a in source):
            return "exchange" if "huanpai" in source else "choose"
    return {"huanpai":"exchange","dingque":"choose"}.get(state.get("stage")) if isinstance(state.get("stage"),str) else None


def _changed(body, state, suits, own):
    update = dict(state, dingque_suits=suits, dingque_suit=own)
    if "dingque" in state:
        update["dingque"] = own
    return dict(body,state=update)


class OpeningVisibility:
    def __init__(self):
        self.pending = OrderedDict()
        self.lock = RLock()

    def prepare(self, body):
        state = body.get("state")
        if not isinstance(state,dict) or body.get("ruleset")!="sichuan":
            return body,None
        options = state.get("room_options")
        if isinstance(options,dict) and options.get("byDingQue")==0:
            return body,None
        phase, suits = _menu(body,state), _suits(state)
        key = _hand_key(body,state) if isinstance(body.get("manual_plan") or {},dict) else None
        me = str(state.get("my_index"))
        public_play = bool(state.get("river") or state.get("melds") or state.get("won_players"))
        for name in ("discards","opponent_melds"):
            values=state.get(name)
            if isinstance(values,dict):
                public_play |= any(bool(v) for v in values.values())
            elif isinstance(values,list):
                public_play |= any(bool(v) for v in values)
        with self.lock:
            entry=self.pending.get(key) if key is not None else None
            if state.get("game_over"):
                self.pending.pop(key,None)
                return body,None
            if phase:
                if key is not None:
                    # An opening popup defines a new visibility boundary even
                    # when a client's local counter still reads last game's 8.
                    if entry is None or entry["phase"]!=phase:
                        entry={"phase":phase,"old_full":set(),"own_confirmed":None,"published":None}
                    if len(suits)==4:
                        entry["old_full"].add(tuple(sorted(suits.items())))
                    self.pending[key]=entry
                    self.pending.move_to_end(key)
                    if len(self.pending)>256:self.pending.popitem(last=False)
                return _changed(body,state,{},None), {"status":"unpublished","phase":phase}
            if entry is None:
                if (not public_play and state.get("river")==[] and len(suits)==4
                        and isinstance(options,dict) and options.get("byDingQue")==1
                        and state.get("opening_dealer_turn") is not True
                        and isinstance(state.get("hand"),list) and len(state["hand"]) in (13,14)
                        and body.get("available") in ([],["discard"])):
                    # A reconnect or plan switch can lose the opening history.
                    # Preserve the native own-suit legality constraint but do
                    # not use unbound peer declarations for a pristine board.
                    own=suits.get(me)
                    if own!=state.get("dingque_suit"):own=None
                    return _changed(body,state,{me:own} if own is not None else {},own), {
                        "status":"unverified","phase":"cold_opening","own_reported":own}
                return body,None
            if not public_play and 0<len(suits)<4 and me in suits and suits[me]==state.get("dingque_suit") and entry["phase"]=="choose":
                entry["own_confirmed"]=suits[me]
            same_unpublished=tuple(sorted(suits.items())) in entry["old_full"]
            # A board event, a complete newly changed map after choosing, or
            # the separate own-only confirmation followed by four entries ties
            # this vector to the hand. A stale pre-exchange map alone cannot.
            published=len(suits)==4 and suits.get(me)==state.get("dingque_suit") and (
                public_play or state.get("opening_dealer_turn") is True or
                not same_unpublished or entry["own_confirmed"]==suits.get(me))
            if published:entry["published"]=suits
            if entry["published"]:
                # Keep the published metadata through the initial actionable
                # snapshot even if the full broadcast first arrives on a wait.
                if public_play and body.get("available"):
                    self.pending.pop(key,None)
                known=entry["published"]
                bound=body if suits==known and state.get("dingque_suit")==known.get(me) else _changed(body,state,known,known.get(me))
                return bound,{"status":"published","suits":known}
            if public_play:
                self.pending.pop(key,None)
                return body,None
            own=entry["own_confirmed"]
            status={"status":"unpublished","phase":"after_exchange" if entry["phase"]=="exchange" else "after_choice"}
            if own is not None:status["own_suit"]=own
            if own is None and entry["phase"]=="choose" and body.get("available")==["discard"]:
                # The actual clients can miss the own-only frame. Follow their
                # current own-suit constraint on an explicit discard menu,
                # without treating a repeated old vector as public peer data.
                if me in suits and suits[me]==state.get("dingque_suit"):
                    own=suits[me]
                    status["own_reported"]=own
            cleaned=_changed(body,state,{me:own} if own is not None else {},own)
            if body.get("available")==["discard"] and entry["phase"]=="exchange" and same_unpublished and own is None:
                status["wait"]=True
            return cleaned,status


def wrap(decide):
    visibility=OpeningVisibility()

    def visible_decision(body):
        sanitized,evidence=visibility.prepare(body)
        if evidence and evidence.get("wait"):
            result={"action_type":"wait","decider":"local","reason":"等待本局定缺确认后出牌"}
        else:
            result=decide(sanitized)
        if not evidence:
            return result
        if evidence["status"]=="published":
            text="本局公开定缺："+"，".join(f"P{p}缺{SUITS[q]}" for p,q in sorted(evidence["suits"].items()))+"。"
        elif "own_suit" in evidence:
            text="本家已缺"+SUITS[evidence["own_suit"]]+"，等待其余座位公布定缺。"
        elif evidence.get("own_reported") is not None:
            text="牌桌当前报本家缺"+SUITS[evidence["own_reported"]]+"，其余座位的定缺尚未核实。"
        else:
            text="本局各家定缺尚未公布。"
        data=dict(result.get("analysis") or {}, opening_lack_visibility=evidence)
        data["explanation"]=(text+"\n"+(data.get("explanation") or result.get("reason") or "")).strip()[:480]
        return dict(result,analysis=data)
    return visible_decision

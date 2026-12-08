"""Fixed training opponents which change only elective, legal pung responses."""
from collections import Counter

STYLES=("native","pairs","progress")


def choose(body, native, decider, style):
    if style not in STYLES:
        raise ValueError("unknown fixed opponent")
    if style=="native" or native.get("action_type") not in ("pass","guo"):
        return native
    menu=set(body.get("available") or ())
    if menu not in ({"peng","guo"},{"peng","pass"}):
        return native
    s=body["state"]
    me=s.get("my_index")
    if (s.get("is_my_turn") is not False or me in (s.get("won_players") or []) or s.get("win_offer")
            or s.get("game_over") or s.get("pending_kind") not in (None,"discard")):
        return native
    h=decider.hand_from_state(s);groups=len(s.get("melds") or [])
    lack=s.get("dingque_suit");offer=decider.tile_to_engine(s.get("pending_tile"))
    if (offer is None or lack not in range(3) or offer//9==lack
            or len(h)+3*groups!=13 or h.count(offer)<2):
        return native
    # Do not dismantle an advanced seven-pair hand or sacrifice existing ready waits.
    held=Counter(h);pairs=sum(n//2 for t,n in held.items() if t//9!=lack)
    if not groups and pairs>=5:
        return native
    before=decider.E.xiangting(h,groups)
    if before<=0:
        return native
    after=h.copy()
    after.remove(offer);after.remove(offer)
    legal={c for c in after if c//9==lack} or set(after)
    def resulting_shanten(discard):
        hand=after.copy();hand.remove(discard)
        return decider.E.xiangting(hand,groups+1)
    best=min(resulting_shanten(c) for c in legal)
    if best>before:
        return native
    if style=="pairs" and (not any(c!=offer and n>=2 and c//9!=lack for c,n in held.items())
                           or (groups==0 and best==before)):
        return native
    return dict(native,action_type="peng",tile_label=decider.label_of(offer))

"""Observed native payment decoding. Flags are audit evidence, never features.

known_flag_payment is the explicitly bounded retrospective factor hypothesis
from the Nov13/14 audit, not a forward scorer or certification of room rules.
"""
import struct

def decode_hu(raw):
    if not isinstance(raw,bytes) or len(raw)!=609 or raw[0] not in (4,5):
        raise ValueError('unsupported native Hu payment packet')
    multipliers=list(struct.unpack_from('<4i',raw,20))
    deltas=list(struct.unpack_from('<4q',raw,68))
    if deltas!=multipliers or sum(deltas)!=0:
        raise ValueError('native payment vectors disagree or do not conserve score')
    winners=[i for i,v in enumerate(deltas) if v>0]
    payers=[i for i,v in enumerate(deltas) if v<0]
    if not winners or not payers:raise ValueError('missing winner or payer')
    zimo=raw[0]==4
    if zimo and (len(winners)!=1 or len({-deltas[p] for p in payers})!=1):
        raise ValueError('unsupported unequal selfdraw payments')
    if not zimo and len(payers)!=1:raise ValueError('ambiguous ron payment source')
    per={}
    for p in winners:
        amount=deltas[p]/len(payers) if zimo else deltas[p]
        if int(amount)!=amount:raise ValueError('fractional payment unit')
        per[str(p)]=int(amount)
    return {'self_draw':zimo,'deltas':deltas,'multipliers':multipliers,
            'root_counts':list(struct.unpack_from('<4i',raw,4)),
            'flags':list(struct.unpack_from('<4I',raw,36)),
            'flags2':list(struct.unpack_from('<4I',raw,52)),
            'winners':winners,'payers':payers,'per_payer':per}

def known_flag_payment(flags,flags2,roots,self_draw,clear_dui=8):
    if clear_dui not in (8,16) or roots<0:raise ValueError('unsupported factor hypothesis')
    patterns={1:1,2:4,4:4,8:8,16:4,32:clear_dui,64:8,128:8,256:16,512:32,1024:32}
    value=max([v for bit,v in patterns.items() if flags&bit] or [1])
    for bit,mult in ((13,2),(14,2),(15,2),(17,2),(22,2),(23,2),(24,2),(25,4),(30,2)):
        if flags&(1<<bit):value*=mult
    if flags&(1<<16):value*=2**roots
    if flags2&1:value*=2
    return min(32,value*(2 if self_draw else 1))

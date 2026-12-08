import struct
import pytest
from training import live_settlement as L

def packet(kind,deltas):
    raw=bytearray(609);raw[0]=kind
    struct.pack_into('<4i',raw,20,*deltas)
    struct.pack_into('<4q',raw,68,*deltas)
    return bytes(raw)

def test_selfdraw_total96_is_three_payers32_not_single_payer96():
    d=L.decode_hu(packet(4,[96,-32,-32,-32]))
    assert d['per_payer']=={'0':32} and len(d['payers'])==3

def test_ron_can_have_multiple_winners_and_separate_payments():
    d=L.decode_hu(packet(5,[-10,2,8,0]))
    assert d['per_payer']=={'1':2,'2':8} and d['payers']==[0]

def test_inconsistent_native_vector_is_rejected():
    b=bytearray(packet(5,[-2,2,0,0]));struct.pack_into('<q',b,68,-3)
    with pytest.raises(ValueError):L.decode_hu(bytes(b))

def test_selfdraw_applies_double_before32_cap():
    assert L.known_flag_payment(4,0,0,False)==4
    assert L.known_flag_payment(4,0,0,True)==8
    assert L.known_flag_payment(4|(1<<16),0,3,True)==32

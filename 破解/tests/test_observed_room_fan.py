"""Observed switches must change only their declared scoring families."""
import pytest
from engine import mj_engine as E

DUI=[0,0,0,1,1,1,9,9,9,10,10,10,4,4]
KA=[18,19,20,19,19,0,1,2,3,4,5,9,10,11]


def test_explicit_two_fan_duidui_changes_standalone_not_legacy_default():
    opts={'byMenQingZhongZhang':0}
    assert E.calc_fan(DUI,room_options=opts)['fan']==2
    value=E.calc_fan(DUI,room_options={**opts,'byDuiDuiHu2Fan':1})
    assert value['fan']==4 and value['types']==['对对胡']
    assert E.calc_fan(DUI,room_options={**opts,'byDuiDuiHu2Fan':0})['fan']==2


def test_disabled_ka_er_is_not_awarded_but_legacy_is_unchanged():
    opts={'byMenQingZhongZhang':0}
    assert E.calc_fan(KA,room_options=opts)['fan']==2
    value=E.calc_fan(KA,room_options={**opts,'byKaErTiao':0})
    assert value['fan']==1 and '卡二条' not in value['types']


def test_normal_absolute_tile_bonus_needs_enabled_switch_and_explicit_context():
    opts={'byMenQingZhongZhang':0,'byKaErTiao':0}
    assert E.calc_fan(KA,context={'juezhang':True},room_options=opts)['fan']==1
    result=E.calc_fan(KA,context={'juezhang':True},room_options={**opts,'byHuJueZhangJiaFan':1})
    assert result['fan']==2 and '绝张' in result['types']
    assert E.calc_fan(KA,room_options={**opts,'byHuJueZhangJiaFan':1})['fan']==1


def test_two_explicit_compound_hypotheses_do_not_silently_relabel_legacy():
    cards=[0,0,0,1,1,1,3,3,3,6,6,6,8,8]
    opts={'byMenQingZhongZhang':0,'byDuiDuiHu2Fan':1}
    assert E.calc_fan(cards,room_options=opts)['fan']==8
    assert E.calc_fan(cards,room_options=opts,clear_duidui_multiplier=8)['fan']==8
    assert E.calc_fan(cards,room_options=opts,clear_duidui_multiplier=16)['fan']==16
    with pytest.raises(ValueError):E.calc_fan(cards,room_options=opts,clear_duidui_multiplier=64)

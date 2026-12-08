from dataclasses import replace
import json
from pathlib import Path
import pytest
from training.net_environment import NetBloodBattleEnv, NetRulesConfig
from training.rules import observed_friend_rules


def test_new_contract_is_distinct_and_legacy_packet_stays_unchanged():
    old=observed_friend_rules(16);before=old.fingerprint()
    new=NetRulesConfig()
    assert new.fingerprint()!=before and old.fingerprint()==before
    assert new.call_transfer and new.max_multiplier==32 and new.kaixin_bonus
    assert replace(new,transfer_mode='split_total').fingerprint()!=new.fingerprint()
    with pytest.raises(ValueError):replace(new,transfer_mode='guess')


def test_actual_2108_kaixin_zimo_per_payer_matches_native_32():
    b=json.loads(Path('diagnostics/20261116-unified-net-value/kaixin5-own-case.json').read_text(encoding='utf8'))
    if 'body' in b:b=b['body']
    s=b['state'];p=s['my_index'];env=NetBloodBattleEnv(2)
    env.hands[p]=[t['suit']*9+t['rank']-1 for t in s['hand']]
    env.current_player=p;env.drawn=True;env.last_draw_player=p;env.last_draw_tile=13
    env.dingque[p]=s['dingque_suit'];env.melds[p]=[];env.meld_kinds[p]=[]
    assert env._value(p,zimo=True,context=env._win_context(True))==32
    assert '夹心五' in env.score_hand(p,context=env._win_context(True))['types']


@pytest.mark.parametrize('mode,expected',[('per_winner',[-12,6,6,0]),('split_total',[-6,3,3,0])])
def test_multi_ron_call_transfer_is_an_explicit_rule_scenario(mode,expected):
    env=NetBloodBattleEnv(2,NetRulesConfig(transfer_mode=mode))
    env.pending={'source':0,'tile':3,'kind':'discard'}
    env.ron_winners=[1,2];env.winners=[1,2]
    env.last_kong={'player':0,'payments':[{'amount':2}]*3}
    # Observe transfer before the next draw; no hidden shape manipulation.
    env._draw=lambda p:None
    env._after_hu()
    assert env.scores==expected and sum(env.scores)==0


def test_inactive_winner_does_not_pay_a_later_selfdraw():
    env=NetBloodBattleEnv(2);env.winners=[3];env.current_player=0
    env._value=lambda *a,**k:32
    env._win(0)
    assert env.scores==[64,-32,-32,0]


def test_middle_bonus_checks_open_meld_terminals_and_retains_concealed_kong():
    env=NetBloodBattleEnv(2);env.hands[0]=[1,2,3,10,11,12,14,14]
    env.melds[0]=[[4]*3,[16]*3];env.meld_kinds[0]=['peng','peng']
    assert '中张' in env.score_hand(0)['types']
    env.melds[0][0]=[0]*3
    assert '中张' not in env.score_hand(0)['types']
    env.melds[0]=[[4]*4,[16]*4];env.meld_kinds[0]=['an','an']
    assert '门清' in env.score_hand(0)['types']


def test_default_simulated_observation_uses_the_verified_native_rule_view():
    from srv.room_rules import bind,clear_multiplier
    env=NetBloodBattleEnv(2)
    b=env.observe()
    assert clear_multiplier(bind(b)['state'])==16
    assert clear_multiplier(bind(NetBloodBattleEnv(2,NetRulesConfig(clear_multiplier=8)).observe())['state']) is None

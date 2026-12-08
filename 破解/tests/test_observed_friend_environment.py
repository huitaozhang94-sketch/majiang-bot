"""Observed subset is explicit; legacy seeds and packet fingerprints stay fixed."""
from collections import Counter
import copy
import hashlib
import json
import random

import pytest

from training.environment import BloodBattleEnv
from training import rules as R


def observed(clear=8, **kwargs):
    factory=getattr(R,'observed_friend_rules',None)
    assert callable(factory), 'Observed-room subset factory must be explicit'
    return factory(clear_multiplier=clear, **kwargs)


def fixture(hands, *, melds=None, kinds=None, discards=None, clear=8):
    e=BloodBattleEnv(1,observed(clear))
    e.hands=[sorted(h) for h in hands]
    e.melds=melds or [[] for _ in range(4)]
    e.meld_kinds=kinds or [['peng' if len(m)==3 else 'ming' for m in ms] for ms in e.melds]
    e.discards=discards or [[] for _ in range(4)]
    e.discard_history=copy.deepcopy(e.discards)
    counts=Counter(t for h in e.hands+e.discards for t in h)
    counts.update(t for ms in e.melds for m in ms for t in m)
    assert all(v<=4 for v in counts.values())
    e.wall=[t for t in range(27) for _ in range(4-counts[t])]
    e.dingque=[2]*4; e.stage='discard'; e.current_player=0; e.drawn=True
    e.opening_dealer_turn=False
    e.last_draw_tile=None; e.last_draw_player=None
    e.assert_invariants()
    return e


def complete_opening(e):
    for _ in range(4): e.step(e.legal_actions()[0])
    for _ in range(4): e.step({'type':'dingque','suit':2})


def test_explicit_factory_preserves_old_fingerprints_and_rejects_cross_profile_scoring():
    assert R.RulesConfig().fingerprint()=='acfa4cb7bbe971bb213086d56070543f1289e9e0d0a996141e3479d576978e0e'
    assert R.ProfitRulesConfig().fingerprint()=='f8d8303fb73fc0d02d0b90d3a7717cea89269964d2af92d30091914a560bb8e9'
    assert R.ProfitRulesConfig(profile=R.PENG_CLEARING_PROFILE).fingerprint()=='33827377b3ea3c848e0855c755b762b33c59982fc14729b5df4b39f33a184725'
    r=observed(); r16=observed(16)
    assert r.profile=='observed-friend-v3-dealer14-clear8'
    assert r16.profile=='observed-friend-v3-dealer14-clear16'
    assert r.max_multiplier==32 and r.haidi_bonus is True
    assert r.scoring=='observed-friend-subset-v1' and r.room_certified is False
    assert r.passed_win=='none' and r.call_transfer is False
    assert set(r.to_dict())==set(R.ProfitRulesConfig().to_dict())
    assert r.fingerprint()!=r16.fingerprint()
    assert BloodBattleEnv(0,r.to_dict()).rules==r
    with pytest.raises(ValueError): observed(4)
    with pytest.raises(ValueError): R.ProfitRulesConfig(scoring='observed-friend-subset-v1')
    with pytest.raises(ValueError): R.RulesConfig(scoring='observed-friend-subset-v1')
    with pytest.raises(ValueError): R.ProfitRulesConfig(profile=r.profile)


def test_legacy_seed42_observation_and_first_draw_are_unchanged():
    e=BloodBattleEnv(42)
    encoded=json.dumps(e.observe(),sort_keys=True,separators=(',',':')).encode()
    assert hashlib.sha256(encoded).hexdigest()=='da0c378cc9cb265bf6d395220cdc50e619333757a418abc671978d0f7f450d0f'
    assert [len(h) for h in e.hands]==[13]*4 and len(e.wall)==56
    complete_opening(e)
    assert e.current_player==0 and len(e.hands[0])==14 and len(e.wall)==55
    assert e.events[-1]=={'type':'draw','player':0,'replacement':False}
    with pytest.raises(ValueError): BloodBattleEnv(42,dealer=0)


@pytest.mark.parametrize('dealer',range(4))
def test_dealer14_is_exchanged_before_lack_then_first_discards_without_draw(dealer):
    e=BloodBattleEnv(42,observed(),dealer=dealer)
    legacy=BloodBattleEnv(42)
    assert e.dealer_index==dealer and len(e.wall)==55
    assert e.exchange_direction==legacy.exchange_direction
    assert e.wall==legacy.wall[:-1]
    for p in range(4):
        assert e.hands[p]==sorted(legacy.hands[p]+([legacy.wall[-1]] if p==dealer else []))
        s=e.observe(p)['state']
        assert s['dealer_index']==dealer and s['opening_dealer_turn'] is False
        assert s['has_drawn'] is False and s.get('drawn_tile') is None
    before=copy.deepcopy(e.hands); choices=[]
    for p in range(4):
        action=e.legal_actions()[0]; choices.append(action['tiles']); e.step(action)
        if p<3: assert e.hands==before
        e.assert_invariants()
    assert [len(h) for h in e.hands]==[13+(p==dealer) for p in range(4)]
    for p in range(4): e.step({'type':'dingque','suit':2}); e.assert_invariants()
    assert e.current_player==dealer and e.stage=='discard'
    assert len(e.wall)==55 and not any(x['type']=='draw' for x in e.events)
    assert e.observe()['state']['opening_dealer_turn'] is True
    assert e.observe()['state']['has_drawn'] is True
    assert e.observe()['state'].get('drawn_tile') is None
    assert e.observe((dealer+1)%4)['state']['has_drawn'] is False
    e.step(next(a for a in e.legal_actions() if a['type']=='discard'))
    assert e.opening_dealer_turn is False
    for _ in range(8):
        if e.stage=='discard':break
        e.step({'type':'guo'})
    assert e.stage=='discard' and e.current_player==(dealer+1)%4
    assert len(e.wall)==54
    e.assert_invariants()


def test_seed_balances_default_dealer_and_explicit_override_is_validated():
    for seed in range(8):
        e=BloodBattleEnv(seed,observed())
        assert e.dealer_index==seed%4
    e.reset(11); assert e.dealer_index==3
    e.reset(11,dealer=2); assert e.dealer_index==2
    for bad in (-1,4,True,1.5,'1'):
        with pytest.raises(ValueError): BloodBattleEnv(1,observed(),dealer=bad)


def test_new_profile_retains_peng_while_clearing_and_does_not_draw_after_peng():
    hand=[0,1,2,3,4,5,6,7,8,17,17,18,19]
    e=fixture([[17],hand,[],[]])
    e.step({'type':'discard','tile':17})
    assert e.current_player==1 and e.stage=='meld_response'
    wall=len(e.wall); e.step({'type':'peng','tile':17})
    assert len(e.wall)==wall and e.observe()['state']['has_drawn'] is False
    assert all(a['type']=='discard' and a['tile']//9==2 for a in e.legal_actions())
    e.assert_invariants()


def test_real_draw_identity_is_only_disclosed_to_current_drawer_and_not_rob_responder():
    wait=[0,1,2,3,4,5,6,7,8,9,9,11,12]
    e=fixture([[],wait,[],[]],melds=[[[10]*3],[],[],[]])
    e.wall.remove(10); e.wall.append(10); e._draw(0)
    assert e.observe()['state']['drawn_tile']=={'suit':1,'rank':2}
    assert e.observe(1)['state']['has_drawn'] is False
    assert e.observe(1)['state'].get('drawn_tile') is None
    e.step({'type':'gang','tile':10,'kind':'bu'})
    assert e.stage=='hu_response' and e.current_player==1
    assert e.observe()['state'].get('pending_kind')=='rob'
    assert e.observe()['state']['has_drawn'] is False
    assert e.observe()['state'].get('drawn_tile') is None
    assert 'juezhang' not in e._win_context(False)
    e.assert_invariants()


def test_juezhang_uses_actual_physical_public_copies_and_known_selfdraw_tile():
    wait=[0,1,2,3,4,5,6,7,8,9,9,11,12]
    e=fixture([[10],wait,[],[]],discards=[[],[],[10,10,10],[]])
    e.step({'type':'discard','tile':10})
    assert e._win_context(False)['juezhang'] is True
    e=fixture([wait,[],[],[]],discards=[[],[],[10,10,10],[]])
    e.wall.remove(10); e.wall.append(10); e._draw(0)
    assert e._win_context(True)['juezhang'] is True
    # Same completed structure without the actual draw identity does not prove
    # which wait was received (e.g. initial dealer14).
    e.last_draw_tile=None; e.last_draw_player=None
    assert 'juezhang' not in e._win_context(True)
    # Discard history includes claimed tiles, so it cannot count as physical4.
    e=fixture([[10],wait,[],[]]);e.discard_history[2]=[10,10,10]
    e.step({'type':'discard','tile':10})
    assert 'juezhang' not in e._win_context(False)


def test_actual_absolute_tile_offer_and_payment_agree_for_ron_and_selfdraw():
    wait=[0,1,2,3,4,5,6,7,8,9,9,11,12]
    e=fixture([[10],wait,[],[]],discards=[[],[],[10,10,10],[]])
    e.step({'type':'discard','tile':10})
    assert e.observe()['state']['win_offer']['payment_per_payer']==16
    assert '绝张' in e.score_hand(1,10,context=e._win_context(False))['types']
    e.step({'type':'hu'})
    assert e.ledger[0]=={'payer':0,'receiver':1,'amount':16,'reason':'hu'}
    e.assert_invariants()
    e=fixture([wait,[],[],[]],discards=[[],[],[10,10,10],[]])
    e.wall.remove(10);e.wall.append(10);e._draw(0)
    assert e.observe()['state']['win_offer']=={'kind':'zimo','payment_per_payer':32,'payers':3,'total_income':96}
    e.step({'type':'zimo'})
    assert e.scores==[96,-32,-32,-32]
    e.assert_invariants()


def test_observed_scoring_switches_and_clear_hypotheses_flow_into_hand_values():
    dui=[0,0,0,1,1,1,9,9,9,10,10,10,4,4]
    e=fixture([dui,[],[],[]])
    assert e.score_hand(0)['fan']==8  # standalone4 * menqing2
    e.rules=R.ProfitRulesConfig(); assert e.score_hand(0)['fan']==4
    ka=[18,19,20,19,19,0,1,2,3,4,5,9,10,11]
    e=fixture([ka,[],[],[]])
    assert e.score_hand(0)['fan']==2 and '卡二条' not in e.score_hand(0)['types']
    for clear,want in ((8,16),(16,32)):
        e=fixture([[8,8],[],[],[]],melds=[[[0]*3,[1]*3,[3]*3,[6]*3],[],[],[]],clear=clear)
        assert e.score_hand(0)['fan']==want  # clear-dui * golden-hook2
        assert e._value(0,zimo=True)==32  # cap follows selfdraw multiplier


def test_observation_does_not_change_when_unknown_allocation_changes():
    e=BloodBattleEnv(13,observed()); complete_opening(e)
    before=e.observe()
    q=(e.current_player+1)%4
    e.hands[q][0],e.wall[0]=e.wall[0],e.hands[q][0]
    e.hands[q].sort();e.wall.reverse()
    assert e.observe()==before
    e.assert_invariants()


def test_observed_public_room_options_match_known_factory_rules_without_clear_hypothesis():
    first=BloodBattleEnv(17,observed(8)); second=BloodBattleEnv(17,observed(16))
    opts=first.observe()['state'].get('room_options')
    assert opts=={'byDuiDuiHu2Fan':1,'byKaErTiao':0,'byHuJueZhangJiaFan':1,
                  'byMenQingZhongZhang':1,'byFengDing':5,'byZiMoJiaBei':2,
                  'byHaiDiLao':1,'byCaGua':1}
    assert second.observe()['state']['room_options']==opts
    # Both actual hidden worlds and unresolved Qingdui payoff variants must
    # leave these known native room facts unchanged.
    assert first.observe()==second.observe()
    first.hands[1][0],first.wall[0]=first.wall[0],first.hands[1][0]
    assert first.observe()['state']['room_options']==opts
    exposed=first.observe()['state']['room_options'];exposed['byDuiDuiHu2Fan']=0
    assert first.observe()['state']['room_options']['byDuiDuiHu2Fan']==1
    assert 'room_options' not in BloodBattleEnv(17).observe()['state']


def test_initial_dealer14_allows_win_without_inventing_draw_identity():
    full=[0,1,2,3,4,5,6,7,8,9,9,9,10,10]
    e=fixture([full,[],[],[]]);e.opening_dealer_turn=True
    assert {'type':'zimo'} in e.legal_actions()
    assert e.observe()['state']['has_drawn'] is True
    assert e.observe()['state'].get('drawn_tile') is None
    assert 'juezhang' not in e._win_context(True)
    assert '天胡' not in e.score_hand(0,zimo=True,context=e._win_context(True))['types']
    e.step({'type':'zimo'});e.assert_invariants()


def test_initial_extra_tile_is_available_for_simultaneous_exchange():
    e=BloodBattleEnv(42,observed(),dealer=2)
    extra=BloodBattleEnv(42).wall[-1]
    for p in range(4):
        choices=e.legal_actions()
        action=next((a for a in choices if p==2 and extra in a['tiles']),choices[0])
        if p==2:assert extra in action['tiles']
        e.step(action);e.assert_invariants()
    assert [len(h) for h in e.hands]==[13,13,14,13]


def test_new_exposed_kong_pays_provider_two_other_active_seats_one():
    e=fixture([[0],[0,0,0],[],[]]); e.step({'type':'discard','tile':0})
    e.step({'type':'gang','tile':0,'kind':'ming'})
    assert e.scores==[-2,4,-1,-1]
    e.assert_invariants()
    e=fixture([[0],[],[0,0,0],[]]); e.step({'type':'discard','tile':0})
    e.step({'type':'gang','tile':0,'kind':'ming'})
    assert e.scores==[-2,-1,4,-1]
    e.assert_invariants()
    e=fixture([[0],[0,0,0],[],[]]); e.winners=[3]
    e.step({'type':'discard','tile':0}); e.step({'type':'gang','tile':0,'kind':'ming'})
    assert e.scores==[-2,3,-1,0]
    e.assert_invariants()
    # Native observed vector: winner seat1, provider seat2.
    e=fixture([[],[0,0,0],[0],[]]); e.current_player=2
    e.step({'type':'discard','tile':0});e.step({'type':'gang','tile':0,'kind':'ming'})
    assert e.scores==[-1,4,-2,-1]
    e.assert_invariants()


def test_new_profile_keeps_concealed_and_added_kong_payments_unchanged():
    e=fixture([[0]*4,[],[],[]]);e.step({'type':'gang','tile':0,'kind':'an'})
    assert e.scores==[6,-2,-2,-2]
    assert e.last_draw_player==0 and e.observe()['state'].get('drawn_tile') is not None
    e.assert_invariants()
    e=fixture([[0],[],[],[]],melds=[[[0]*3],[],[],[]])
    e.step({'type':'gang','tile':0,'kind':'bu'})
    assert e.scores==[3,-1,-1,-1]
    e.assert_invariants()


@pytest.mark.parametrize('clear',[8,16])
def test_new_profile_random_legal_games_keep_108_tiles_and_zero_sum(clear):
    for seed in range(4):
        e=BloodBattleEnv(seed,observed(clear)); rng=random.Random(seed)
        for _ in range(800):
            e.assert_invariants()
            if e.terminal:break
            actions=e.legal_actions();wins=[a for a in actions if a['type'] in ('hu','zimo')]
            e.step(wins[0] if wins else rng.choice(actions))
        assert e.terminal


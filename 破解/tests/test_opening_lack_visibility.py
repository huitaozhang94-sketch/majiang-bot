from live_advice.opening_visibility import OpeningVisibility, wrap
from training.public_opening_environment import PublicOpeningEnvironment


def request(menu, suits, *, own=0, room="test-table", river=None):
    return dict(ruleset="sichuan",room=room,device_id="fixture",manual_plan={"scope_id":"fixture-hand"},
        available=menu,state=dict(round_number=1,my_index=0,dingque_suits=suits,dingque_suit=own,
            room_options={"byDingQue":1},hand=[],river=river or [],discards={},melds=[],opponent_melds={}))


OLD={"0":0,"1":1,"2":1,"3":1}
NEW={"0":0,"1":2,"2":2,"3":2}


def test_early_phase_sanitizes_before_core_and_holds_phantom_discard():
    observed=[]
    def decide(body):
        observed.append(body["state"])
        return {"action_type":"huanpai","analysis":{}}
    wrapped=wrap(decide)
    original=request(["huanpai"],OLD)
    result=wrapped(original)
    assert observed[-1]["dingque_suits"]=={} and observed[-1]["dingque_suit"] is None
    assert original["state"]["dingque_suits"]==OLD and result["action_type"]=="huanpai"
    assert wrapped(request(["discard"],OLD))["action_type"]=="wait" and len(observed)==1
    assert len(wrapped(request(["discard"],OLD,room="other")))==2
    assert observed[-1]["dingque_suits"]==OLD


def test_partial_then_full_reveal_without_first_discard_even_if_suits_repeat():
    view=OpeningVisibility()
    view.prepare(request(["dingque"],OLD))
    b,status=view.prepare(request([],{"0":0}))
    assert status["status"]=="unpublished" and b["state"]["dingque_suits"]=={"0":0}
    for menu in ([],["discard"]):
        b,status=view.prepare(request(menu,OLD))
        assert status["status"]=="published" and b["state"]["dingque_suits"]==OLD


def test_complete_new_broadcast_without_any_prior_own_only_frame():
    view=OpeningVisibility()
    assert view.prepare(request(["dingquewan","dingquetong","dingquetiao"],OLD))[1]["status"]=="unpublished"
    assert view.prepare(request([],NEW))[1]["suits"]==NEW
    assert view.prepare(request(["discard"],NEW,river=[{"suit":0,"rank":1}]))[1]["suits"]==NEW
    assert view.prepare(request(["discard"],NEW,river=[{"suit":0,"rank":1}]))[1] is None


def test_no_new_wait_after_choosing_or_changing_scope_with_identical_old_map():
    view=OpeningVisibility()
    view.prepare(request(["dingque"],OLD))
    clean,status=view.prepare(request(["discard"],OLD))
    assert not status.get("wait") and clean["state"]["dingque_suits"]=={"0":0} and status["own_reported"]==0
    changed=request(["discard"],OLD)
    changed["manual_plan"]={"scope_id":"new-scope"}
    changed["state"]["hand"]=[{"suit":0,"rank":i%9+1} for i in range(14)]
    cleaned,status=view.prepare(changed)
    assert not status.get("wait") and status["status"]=="unverified" and cleaned["state"]["dingque_suits"]=={"0":0}
    view.prepare(request([],{"0":0,"2":1}))
    clean,status=view.prepare(request(["discard"],{}))
    assert status["own_suit"]==0 and clean["state"]["dingque_suits"]=={"0":0} and not status.get("wait")


def test_confirmed_map_survives_a_partial_snapshot_at_the_first_legal_action():
    view=OpeningVisibility()
    view.prepare(request(["dingque"],OLD))
    view.prepare(request([],NEW))
    clean,status=view.prepare(request(["discard"],{}))
    assert status["status"]=="published" and clean["state"]["dingque_suits"]==NEW


def test_other_rules_and_disabled_lack_pass_through():
    view=OpeningVisibility()
    b=request(["dingque"],OLD)
    for body in (dict(b,ruleset="other"),dict(b,state=dict(b["state"],room_options={"byDingQue":0}))):
        assert view.prepare(body)==(body,None)


def test_training_only_shows_committed_private_choice_to_its_owner_until_reveal():
    env=PublicOpeningEnvironment(7,dealer=2)
    for seat in range(4):
        assert env.observe()["state"]["dingque_suits"]==[None]*4
        env.step(env.legal_actions()[0])
    picks=[2,2,1,2]
    for p,s in enumerate(picks):
        assert env.stage=="dingque" and env.current_player==p
        for observer in range(4):
            expect=[None]*4
            if observer<p:expect[observer]=picks[observer]
            assert env.observe(observer)["state"]["dingque_suits"]==expect
        env.step(dict(type="dingque",suit=s))
    assert env.stage=="discard" and env.current_player==2 and len(env.wall)==55
    assert all(env.observe(p)["state"]["dingque_suits"]==picks for p in range(4))

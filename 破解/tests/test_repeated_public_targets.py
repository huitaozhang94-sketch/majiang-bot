from training.repeated_public_targets import candidate_root


class ReadyRoot:
    terminal=False
    stage='discard'
    current_player=0
    hands=[[0,0,1,2,3,4,5,6,7,8,9,10,11,12]]
    melds=[[]]
    def _clean(self,p):return True
    def legal_actions(self):return [{'type':'discard','tile':t} for t in sorted(set(self.hands[0]))]


def test_ready_discard_pools_are_not_silently_dropped(monkeypatch):
    import training.repeated_public_targets as module
    monkeypatch.setattr(module,'xiangting',lambda hand,mk:0)
    env=ReadyRoot();root=candidate_root(env)
    assert root['readiness']=='ready' and root['kind']=='discard_ev'
    assert root['pool']==env.legal_actions()


def test_mixed_ready_and_breaking_ready_choices_stay_in_same_complete_pool(monkeypatch):
    import training.repeated_public_targets as module
    monkeypatch.setattr(module,'xiangting',lambda hand,mk:0 if hand.count(0)==1 else 1)
    env=ReadyRoot();root=candidate_root(env)
    assert root['readiness']=='ready' and root['pool']==env.legal_actions()

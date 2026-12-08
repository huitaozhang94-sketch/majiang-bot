import pytest


def test_phase_sampling_retains_a_later_root_of_the_same_decision_kind():
    from training.phase_sampling import sampling_key
    assert len({sampling_key('discard_ev',n) for n in (55,36,35,18,17,0)})==3
    assert sampling_key('discard_ev',17)!=sampling_key('discard_ev',18)
    assert sampling_key('meld_response',36)!=sampling_key('own_kong',36)


def test_unknown_wall_or_wrong_kind_is_rejected():
    from training.phase_sampling import sampling_key
    for kind,wall in [('discard_ev',None),('discard_ev',-1),('discard_ev',True),('hu',12)]:
        with pytest.raises(ValueError):sampling_key(kind,wall)

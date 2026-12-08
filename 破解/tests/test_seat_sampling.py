"""A rotating actor must also cover roles relative to the rotating dealer."""
from collections import Counter


def test_registered_prefix_covers_every_dealer_relative_actor_role():
    from training.seat_sampling import actor_for_ordinal
    first=[(i%4,(actor_for_ordinal(776000+i,i)-i%4)%4) for i in range(16)]
    assert Counter(first)==Counter({(dealer,role):1 for dealer in range(4) for role in range(4)})
    all_roles=[(actor_for_ordinal(776000+i,i)-(776000+i)%4)%4 for i in range(128)]
    assert Counter(all_roles)==Counter({0:32,1:32,2:32,3:32})


def test_sampling_rejects_invalid_external_ids():
    import pytest
    from training.seat_sampling import actor_for_ordinal
    for seed,ordinal in [(0,-1),(True,0),(1,False),(1.5,0)]:
        with pytest.raises(ValueError):actor_for_ordinal(seed,ordinal)

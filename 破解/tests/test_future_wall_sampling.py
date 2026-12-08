from collections import Counter
from training.net_environment import NetBloodBattleEnv
from training.terminal_targets import root_digest
from training.payout_labels import public_observation
from training.future_wall_sampling import sample_future_wall


def test_wall_sampling_preserves_public_state_and_all_current_hidden_hands():
    e=NetBloodBattleEnv(47);before=root_digest(e);old=public_observation(e)
    other=sample_future_wall(e,918)
    assert other is not e
    assert other.wall!=e.wall and Counter(other.wall)==Counter(e.wall)
    assert other.hands==e.hands and other.legal_actions()==e.legal_actions()
    assert public_observation(other)==old
    assert root_digest(e)==before
    assert other.assert_invariants()
    assert sample_future_wall(e,918).wall==other.wall


def test_no_remaining_draws_is_a_valid_identical_wall_control():
    e=NetBloodBattleEnv(9)
    while not e.terminal:
        legal=e.legal_actions();e.step(next((a for a in legal if a['type']=='guo'),legal[0]))
    assert not e.wall
    other=sample_future_wall(e,11)
    assert other.wall==[] and other.hands==e.hands
    assert other.assert_invariants()

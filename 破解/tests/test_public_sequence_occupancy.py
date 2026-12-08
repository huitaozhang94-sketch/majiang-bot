import numpy as np

from training.public_sequence_occupancy import observations


def test_complete_run_and_outer_tiles_have_different_inventory_requirements():
    state = dict(won_players=[2], dingque_suits={'0':0,'1':2,'2':2,'3':1}, river=[])
    stock = np.ones(27)
    caps = np.array([20,10,10,10])
    # No 3-dot remains outside while both 2- and 4-dots remain unlocated.
    stock[11] = 0
    locations = np.repeat((stock/4)[:,None],4,axis=1)
    def pairs(s):
        return [r for r in observations(s,stock,caps,[1,2,3],locations) if r['start']==10]
    result = pairs(state)
    assert len(result)==1 and result[0]['target']=='outer_pair'
    assert result[0]['seats']==[1] and result[0]['codes']==(10,12)
    assert pairs(dict(state,hands=[list(range(27))]*4,wall=[11]))==result
    caps[1]=1  # A player with four groups can only hold a single concealed tile.
    assert not pairs(state)

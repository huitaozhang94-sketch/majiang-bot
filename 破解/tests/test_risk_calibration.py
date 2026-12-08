import copy
import unittest
from training import risk_calibration as R

class RiskCalibrationTests(unittest.TestCase):
    def test_hidden_data_does_not_change_public_features(self):
        s={'hand':[{'suit':0,'rank':1}],'melds':[],'discards':{},'opponent_melds':{},'dingque_suits':{'1':2,'2':1,'3':0},'my_index':0,'remaining_tiles':30}
        other=copy.deepcopy(s);other.update(opponent_hands=[[1]*13]*3,wall=[26]*50)
        self.assertEqual(R.features(s,0),R.features(other,0))
        self.assertTrue(all(0<=x<=1 for x in R.features(s,0)))
    def test_fit_learns_signal_on_disjoint_games(self):
        rows=[{'seed':seed,'x':[1.,float(seed%2)],'y':seed%2} for seed in range(100)]
        model=R.fit(rows[:80],epochs=12);m=R.metrics(rows[80:],model)
        self.assertGreater(m['auc'],.95);self.assertLess(m['brier'],.1)
    def test_split_retains_whole_games(self):
        rows=[{'seed':s,'x':[1.],'y':0} for s in range(10) for _ in range(3)]
        a,b=R.split(rows,6)
        self.assertFalse({r['seed'] for r in a}&{r['seed'] for r in b})
        self.assertEqual(len(a),18)
        with self.assertRaises(ValueError):R.split(rows,10)

import copy
import unittest
from training.goal_metrics import assess

def report(n=100,winning=90,dealing=25):
    pairs=[]
    for seed in range(n):
        games=[{'seed':seed,'candidate_seat':seat,'terminal':True,
                'hu':[int(seed<winning)]*4,'dealin':[int(seed<dealing)]*4} for seat in (0,1)]
        pairs.append({'seed':seed,'valid':True,'games':games})
    return {'valid':True,'errors':[],'pairs':pairs}

class GoalMetricTests(unittest.TestCase):
    def test_hitting_sample_rates_is_not_confident_completion(self):
        r=assess(report())
        self.assertTrue(r['point_targets_met']);self.assertFalse(r['conservative_targets_met'])
        self.assertFalse(r['real_game_verification'])
    def test_perfect_small_sample_does_not_certify_ninety_percent(self):
        self.assertFalse(assess(report(2,2,0))['conservative_targets_met'])
    def test_more_strong_independent_evidence_can_meet_statistical_targets(self):
        self.assertTrue(assess(report(1000,970,50))['conservative_targets_met'])
    def test_duplicate_and_incomplete_data_rejected(self):
        for kind in ('duplicate','terminal','error'):
            r=report()
            if kind=='duplicate':r['pairs'][-1]=copy.deepcopy(r['pairs'][0])
            elif kind=='terminal':r['pairs'][0]['games'][0]['terminal']=False
            else:r['errors']=['bad']
            with self.subTest(kind=kind),self.assertRaises(ValueError):assess(r)

    def test_confidence_checks_marginal_hu_not_requirement_that_both_seats_win(self):
        r=report(10000,10000,0)
        for pair in r['pairs'][8800:]:pair['games'][0]['hu'][0]=0
        a=assess(r)
        self.assertAlmostEqual(a['hu_rate'],.94)
        self.assertTrue(a['conservative_targets_met'])

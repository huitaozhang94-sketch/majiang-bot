import copy
import unittest


class ConstraintObjectiveTests(unittest.TestCase):
    def api(self):
        from training import constraint_objective
        return constraint_objective

    def games(self,n,hu,dealin,start=0):
        return [{'seed':start+i,'candidate_seat':0,'terminal':True,
                 'hu':[int(i<hu),0,0,0],'dealin':[int(i<dealin),0,0,0]} for i in range(n)]

    def test_duals_reverse_preference_for_fixed_scalar_reward_counterexample(self):
        C=self.api();state=C.new_state()
        # Fixed hu-dealin reward prefers .80/.10 over the target .90/.25.
        self.assertGreater(.80-.10,.90-.25)
        for i in range(20):
            state,metrics=C.update(state,self.games(20,16,2,start=20*i),learning_rate=.1)
        self.assertGreater(state['hu_weight'],1.)
        self.assertLess(state['dealin_weight'],1.)
        self.assertGreater(C.score(state,.90,.25),C.score(state,.80,.10))
        self.assertFalse(metrics['point_targets_met'])

    def test_excess_dealin_and_low_hu_increase_both_constraint_pressures(self):
        C=self.api();state=C.new_state()
        changed,metrics=C.update(state,self.games(20,14,7))
        self.assertGreater(changed['hu_weight'],state['hu_weight'])
        self.assertGreater(changed['dealin_weight'],state['dealin_weight'])
        self.assertEqual(metrics['hu_rate'],.7);self.assertEqual(metrics['dealin_rate'],.35)
        self.assertEqual(state,C.new_state())

    def test_meeting_both_boundaries_keeps_weights_and_reports_exact_targets(self):
        C=self.api();state=C.new_state();changed,metrics=C.update(state,self.games(20,18,5))
        self.assertEqual(state['hu_weight'],changed['hu_weight'])
        self.assertEqual(state['dealin_weight'],changed['dealin_weight'])
        self.assertTrue(metrics['point_targets_met'])
        self.assertEqual(metrics['target_hu_rate'],.90);self.assertEqual(metrics['target_dealin_rate'],.25)

    def test_invalid_batches_do_not_change_duals(self):
        C=self.api();state=C.new_state();before=copy.deepcopy(state)
        bad=self.games(2,1,1);bad[-1]['terminal']=False
        with self.assertRaises(ValueError):C.update(state,bad)
        bad=self.games(2,1,1);bad[1]['seed']=bad[0]['seed']
        with self.assertRaises(ValueError):C.update(state,bad)
        with self.assertRaises(ValueError):C.update(state,[])
        self.assertEqual(state,before)

    def test_advantage_uses_separate_event_baselines(self):
        C=self.api();state=C.new_state();state.update(hu_weight=3.,dealin_weight=2.)
        self.assertAlmostEqual(C.advantage(state,1,0,.6,.2),3*.4+2*.2)
        self.assertAlmostEqual(C.advantage(state,0,1,.6,.2),-3*.6-2*.8)


if __name__=='__main__':unittest.main()

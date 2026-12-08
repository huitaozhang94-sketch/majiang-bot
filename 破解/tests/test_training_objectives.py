import unittest
from training import runner

class ObjectiveTests(unittest.TestCase):
    def test_win_safety_rewards_hu_and_penalizes_dealin_even_when_score_high(self):
        self.assertTrue(hasattr(runner,'episode_reward'),'missing explicit training objective')
        safe={'scores':[0]*4,'hu':[1,0,0,0],'dealin':[0]*4}
        risky={'scores':[64,0,0,-64],'hu':[1,0,0,0],'dealin':[1,0,0,0]}
        losing={'scores':[0]*4,'hu':[0]*4,'dealin':[0]*4}
        self.assertEqual(runner.episode_reward(safe,0,'win_safety'),2.)
        self.assertLess(runner.episode_reward(risky,0,'win_safety'),.1)
        self.assertGreater(runner.episode_reward(safe,0,'win_safety'),runner.episode_reward(losing,0,'win_safety'))

    def test_old_score_objective_remains_compatible(self):
        self.assertTrue(hasattr(runner,'episode_reward'))
        self.assertEqual(runner.episode_reward({'scores':[32,0,0,-32]},0,'net_score'),1.)
        with self.assertRaises(ValueError):runner.episode_reward({},0,'unknown')

    def test_live_training_records_and_uses_requested_objective(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        def episode(task):
            seed,model,*_=task
            x=[[1.]+[0.]*(len(model['weights'])-1),[0.]*len(model['weights'])]
            return seed,{'scores':[0]*4,'hu':[1,0,0,0],'dealin':[0]*4,'policy_stats':{}},[(x,0,[.5,.5])],None
        with tempfile.TemporaryDirectory() as d,patch('training.runner._train_live_episode',side_effect=episode):
            result=runner.train_live(episodes=1,workers=1,learning_rate=.1,objective='win_safety',output=Path(d)/'x.json')
        self.assertAlmostEqual(result['weights'][0],.1)
        self.assertEqual(result['training']['objective'],'win_safety')

if __name__=='__main__':unittest.main()

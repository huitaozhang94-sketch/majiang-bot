from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np


class FullRunnerTests(unittest.TestCase):
    def api(self):
        from training import full_runner
        return full_runner

    def test_complete_game_collects_all_stages_with_public_features(self):
        R=self.api();from training.full_policy import new_model,STATE_DIM,ACTION_DIM
        from training.rules import RulesConfig
        model=new_model(RulesConfig().fingerprint())
        game,trajectory=R.play_game(52000,model,0,training=True)
        self.assertTrue(game['terminal']);self.assertEqual(sum(game['scores']),0)
        self.assertTrue(trajectory)
        self.assertGreater(game['policy_stats'].get('stage_huanpai',0),0)
        self.assertGreater(game['policy_stats'].get('stage_dingque',0),0)
        self.assertGreater(game['policy_stats'].get('stage_discard',0),0)
        for record in trajectory:
            self.assertEqual(record['state'].shape,(STATE_DIM,))
            self.assertEqual(record['actions'].shape[1],ACTION_DIM)
            self.assertNotIn('hands',record);self.assertNotIn('wall',record)

    def test_failed_batch_does_not_update_and_consumed_seeds_cannot_resume(self):
        R=self.api()
        def fake(task):
            seed=task[0]
            if seed==2:return seed,None,None,'failed game'
            return seed,{'scores':[0]*4,'candidate_seat':0,'hu':[0]*4,'dealin':[0]*4,'policy_stats':{}},[],None
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=fake):
            path=Path(d)/'candidate.json'
            model=R.train(episodes=2,seed_start=1,batch_size=2,workers=1,output=path)
            self.assertEqual(model['training']['episodes'],0)
            self.assertEqual(model['training']['train_seeds'],[1,2])
            self.assertTrue(model['training']['last_run']['errors'])
            self.assertTrue(np.all(model['params']['actor_out']==0))
            with self.assertRaisesRegex(ValueError,'overlap'):
                R.train(episodes=1,seed_start=2,workers=1,resume=path,output=path)

    def test_evaluation_rejects_training_seed_or_changed_source(self):
        R=self.api();from training.full_policy import new_model,save_model
        from training.rules import RulesConfig
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'model.json';m=new_model(RulesConfig().fingerprint())
            m['training'].update(train_seeds=[52000],source_sha256=R.source_fingerprint())
            save_model(m,path)
            with self.assertRaisesRegex(ValueError,'overlap'):
                R.evaluate(model_path=path,pairs=1,seed_start=52000,output=Path(d)/'e.json',workers=1)
            with patch.object(R,'source_fingerprint',return_value='changed'),self.assertRaisesRegex(ValueError,'source'):
                R.evaluate(model_path=path,pairs=1,seed_start=1001200,output=Path(d)/'e.json',workers=1)

    def test_source_hash_covers_shared_public_feature_and_environment_dependencies(self):
        R=self.api();before=R.source_fingerprint();original=Path.read_bytes
        for name in ('policy.py','environment.py','rules.py','runner.py'):
            def changed(path):
                data=original(path)
                return data+b'\n# simulated dependency change' if path.name==name else data
            with self.subTest(file=name),patch.object(Path,'read_bytes',changed):
                self.assertNotEqual(before,R.source_fingerprint())


if __name__=='__main__':unittest.main()

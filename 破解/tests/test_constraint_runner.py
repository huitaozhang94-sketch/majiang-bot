from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class ConstraintRunnerTests(unittest.TestCase):
    def api(self):
        from training import constraint_runner
        return constraint_runner

    def test_complete_round_collects_event_heads_and_valid_forecasts(self):
        R=self.api();from training import constraint_policy as P
        from training.rules import RulesConfig
        model=P.new_model(RulesConfig().fingerprint())
        game,records=R.play_game(56000,model,0,training=True)
        self.assertTrue(game['terminal']);self.assertEqual(sum(game['scores']),0)
        self.assertTrue(records);self.assertEqual(records[0]['value'].shape,(2,))
        forecast=R.forecast_metrics(game,records)
        self.assertGreater(forecast['count'],0)
        self.assertAlmostEqual(forecast['hu']['brier'],.25)
        self.assertAlmostEqual(forecast['dealin']['brier'],.25)

    def test_failed_batch_cannot_change_actor_optimizer_or_duals(self):
        R=self.api();from training import constraint_policy as P
        from training.rules import RulesConfig
        original=P.new_model(RulesConfig().fingerprint());seen=[]
        def episode(task):
            seed,model,_=task;seen.append((model['constraints'].copy(),P.fingerprint(model)))
            return seed,None,None,'failure'
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=episode):
            model=R.train(episodes=2,seed_start=56000,batch_size=2,workers=1,output=Path(d)/'m.json')
            self.assertEqual(model['constraints'],original['constraints'])
            self.assertNotIn('optimizer_state',model)
            self.assertEqual(model['training']['episodes'],0)
            self.assertEqual(model['training']['train_seeds'],[56000,56001])
            self.assertEqual(seen[0],seen[1])

    def test_conversion_lineage_and_exposed_seeds_block_reuse(self):
        R=self.api();from training import full_policy as F
        from training.rules import RulesConfig
        with tempfile.TemporaryDirectory() as d:
            old=F.new_model(RulesConfig().fingerprint());old['training'].update(episodes=1280,train_seeds=[56000],source_sha256='a'*64)
            path=Path(d)/'old.json';F.save_model(old,path)
            with self.assertRaisesRegex(ValueError,'overlap'):
                R.train(episodes=1,seed_start=56000,pretrained=path,workers=1,output=Path(d)/'new.json')

    def test_evaluation_rejects_training_seed_and_historical_formal_seed(self):
        R=self.api();from training import constraint_policy as P
        from training.rules import RulesConfig
        model=P.new_model(RulesConfig().fingerprint());model['training'].update(source_sha256=R.source_fingerprint(),train_seeds=[1001400])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'model.json';P.save_model(model,path)
            with self.assertRaisesRegex(ValueError,'overlap'):
                R.evaluate(path,pairs=1,seed_start=1001400,workers=1,output=Path(d)/'e.json')
            with self.assertRaisesRegex(ValueError,'exposed|historical'):
                R.evaluate(path,pairs=1,seed_start=1001300,workers=1,output=Path(d)/'e.json')

    def test_source_fingerprint_covers_constraint_rules_and_actor(self):
        R=self.api();before=R.source_fingerprint();read=Path.read_bytes
        for name in ('constraint_objective.py','constraint_policy.py','constraint_runner.py','full_policy.py','environment.py'):
            def changed(path):
                data=read(path);return data+b'\n# changed' if path.name==name else data
            with self.subTest(source=name),patch.object(Path,'read_bytes',changed):
                self.assertNotEqual(before,R.source_fingerprint())

    def test_malformed_success_result_cannot_commit_a_partial_batch(self):
        R=self.api();from training import constraint_policy as P
        from training.environment import BloodBattleEnv
        from training.rules import RulesConfig
        import random
        def episode(task):
            seed,model,_=task;env=BloodBattleEnv(seed)
            _,record=P.choose(model,env.observe(),env.legal_actions(),0,random.Random(1))
            game={'seed':seed,'candidate_seat':seed%4,'terminal':True,'steps':1,
                  'scores':[0]*4,'rules_fingerprint':RulesConfig().fingerprint(),
                  'hu':[1,0,0,0],'dealin':[0]*4}
            # A worker result missing its statistics must fail before commit.
            return seed,game,[record],None
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=episode):
            model=R.train(episodes=1,seed_start=56000,batch_size=1,workers=1,output=Path(d)/'m.json')
            self.assertEqual(model['training']['episodes'],0)
            self.assertEqual(model['constraints']['updates'],0)
            self.assertNotIn('optimizer_state',model)
            self.assertTrue(model['training']['last_run']['errors'])

    def test_successful_batch_updates_actor_with_old_duals_then_commits_new_duals(self):
        R=self.api();from training import constraint_policy as P
        from training.environment import BloodBattleEnv
        from training.rules import RulesConfig
        import random
        observed=[];original_update=P.update
        def episode(task):
            seed,model,_=task;env=BloodBattleEnv(seed)
            _,record=P.choose(model,env.observe(),env.legal_actions(),0,random.Random(1))
            game={'seed':seed,'candidate_seat':seed%4,'terminal':True,'steps':1,
                  'scores':[0]*4,'rules_fingerprint':RulesConfig().fingerprint(),
                  'hu':[0]*4,'dealin':[0]*4,'policy_stats':{'compared':1,'changed':0}}
            return seed,game,[record],None
        def update(model,rows,learning_rate):
            observed.append(dict(model['constraints']))
            return original_update(model,rows,learning_rate)
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=episode),patch.object(P,'update',side_effect=update):
            path=Path(d)/'m.json'
            model=R.train(episodes=2,seed_start=56000,batch_size=2,workers=1,output=path)
            self.assertEqual(model['training']['episodes'],2)
            self.assertEqual(observed[0]['hu_weight'],1.);self.assertEqual(observed[0]['updates'],0)
            self.assertAlmostEqual(model['constraints']['hu_weight'],1.09)
            self.assertAlmostEqual(model['constraints']['dealin_weight'],.975)
            self.assertEqual(model['constraints']['updates'],1)
            loaded=P.load_model(path,RulesConfig().fingerprint())
            self.assertEqual(P.fingerprint(loaded),P.fingerprint(model))


if __name__=='__main__':unittest.main()

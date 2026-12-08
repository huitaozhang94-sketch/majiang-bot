from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class CandidateRunnerTests(unittest.TestCase):
    def test_full_game_collects_public_candidate_features_without_extra_teacher_calls(self):
        from training import constraint_runner as R,candidate_policy as P,full_runner as B
        from training.rules import RulesConfig
        teacher=B.live_baseline_action
        with patch.object(B,'live_baseline_action',wraps=teacher) as call:
            game,records=R.play_game(56400,P.new_model(RulesConfig().fingerprint()),0,training=True)
        self.assertTrue(game['terminal']);self.assertEqual(sum(game['scores']),0)
        self.assertEqual(call.call_count,game['steps'])
        self.assertTrue(all(r['actions'].shape[1]==P.ACTION_DIM for r in records))
        self.assertTrue(any(r['actions'][:,P.BASE_DIM+P.EXTRA_FEATURES.index('risk_known')].any() for r in records))

    def test_runner_explicitly_converts_v2_and_keeps_seed_exposure(self):
        from training import constraint_runner as R,constraint_policy as C,candidate_policy as P
        from training.rules import RulesConfig
        base=C.new_model(RulesConfig().fingerprint());base['training'].update(episodes=256,train_seeds=[56000],source_sha256='a'*64)
        schemas=[]
        def episode(task):
            seed,model,_=task;schemas.append(model['schema']);return seed,None,None,'test batch failure'
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=episode):
            before=Path(d)/'old.json';C.save_model(base,before)
            model=R.train(episodes=1,seed_start=56400,workers=1,pretrained=before,candidate_features=True,output=Path(d)/'new.json')
            self.assertEqual(schemas,[P.VERSION]);self.assertEqual(model['training']['train_seeds'],[56000,56400])
            self.assertEqual(model['training']['episodes'],0)

    def test_candidate_model_load_and_historical_test_exclusion(self):
        from training import constraint_runner as R,candidate_policy as P
        from training.rules import RulesConfig
        model=P.new_model(RulesConfig().fingerprint());model['training']['source_sha256']=R.source_fingerprint()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'model.json';P.save_model(model,path)
            with self.assertRaisesRegex(ValueError,'historical|exposed'):
                R.evaluate(path,pairs=1,seed_start=1001400,workers=1,output=Path(d)/'e.json')

    def test_source_hash_includes_public_candidate_policy(self):
        from training import constraint_runner as R
        original=Path.read_bytes;before=R.source_fingerprint()
        def changed(path):return original(path)+(b'\n# changed' if path.name=='candidate_policy.py' else b'')
        with patch.object(Path,'read_bytes',changed):self.assertNotEqual(before,R.source_fingerprint())


if __name__=='__main__':unittest.main()

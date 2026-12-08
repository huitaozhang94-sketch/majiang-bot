from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class ProximalRunnerTests(unittest.TestCase):
    def test_complete_public_game_routes_v5(self):
        from training import proximal_policy as P,constraint_runner as R
        from training.rules import RulesConfig
        game,records=R.play_game(57700,P.new_model(RulesConfig().fingerprint()),0,training=True)
        self.assertTrue(game['terminal']);self.assertEqual(sum(game['scores']),0)
        self.assertTrue(records);self.assertTrue(all(r['actions'].shape[1]==86 for r in records))

    def test_explicit_parent_conversion_records_failed_seed_and_schema(self):
        from training import proximal_policy as P,candidate_policy as D,constraint_runner as R
        from training.rules import RulesConfig
        base=D.new_model(RulesConfig().fingerprint(),normalize_actor=True)
        base['training'].update(episodes=512,train_seeds=[57000],source_sha256='a'*64)
        seen=[]
        def failed(task):
            seed,model,_=task;seen.append(model['schema']);return seed,None,None,'test failure'
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=failed):
            parent=Path(d)/'parent.json';D.save_model(base,parent)
            m=R.train(episodes=1,seed_start=57700,workers=1,pretrained=parent,proximal=True,output=Path(d)/'new.json')
            self.assertEqual(seen,[P.VERSION]);self.assertEqual(m['training']['train_seeds'],[57000,57700])
            self.assertEqual(m['training']['episodes'],0);self.assertEqual(m['constraints']['updates'],0)

    def test_wrong_resume_and_seed_overlap_rejected(self):
        from training import proximal_policy as P,candidate_policy as D,constraint_runner as R
        from training.rules import RulesConfig
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.json';base=D.new_model(RulesConfig().fingerprint(),normalize_actor=True)
            base['training']['source_sha256']=R.source_fingerprint();D.save_model(base,path)
            with self.assertRaisesRegex(ValueError,'schema|proximal'):
                R.train(episodes=1,workers=1,resume=path,proximal=True)
            m=P.new_model(RulesConfig().fingerprint());m['training'].update(source_sha256=R.source_fingerprint(),train_seeds=[57700])
            P.save_model(m,path)
            with self.assertRaisesRegex(ValueError,'overlap'):
                R.train(episodes=1,seed_start=57700,workers=1,resume=path,proximal=True)

    def test_v5_hash_and_evaluation_label(self):
        from training import proximal_policy as P,constraint_runner as R
        from training.rules import RulesConfig
        before=R.source_fingerprint();read=Path.read_bytes
        def changed(path):return read(path)+(b'\n# changed' if path.name=='proximal_policy.py' else b'')
        with patch.object(Path,'read_bytes',changed):self.assertNotEqual(before,R.source_fingerprint())
        m=P.new_model(RulesConfig().fingerprint());m['training']['source_sha256']=R.source_fingerprint()
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_pair',return_value={'seed':1001700,'valid':False,'error':'test failure'}):
            path=Path(d)/'m.json';P.save_model(m,path)
            e=R.evaluate(path,pairs=1,seed_start=1001700,workers=1,output=Path(d)/'e.json')
            self.assertEqual(e['candidate_kind'],'offline_candidate_proximal_v5');self.assertFalse(e['valid'])


if __name__=='__main__':unittest.main()

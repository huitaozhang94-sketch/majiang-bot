import copy
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch


class CounterfactualRunnerTests(unittest.TestCase):
    def fixture(self):
        from training import counterfactual_policy as P
        from training.rules import RulesConfig
        return P.new_model(RulesConfig().fingerprint())

    def test_main_path_unchanged_by_collection_and_branches_are_complete_public_data(self):
        from training import counterfactual_runner as R,full_policy as F
        m=self.fixture();a,plain=R.play_game(58400,m,0,training=True)
        b,batch=R.play_game(58400,m,0,training=True,collect_branches=True)
        self.assertEqual(a,b);self.assertEqual(len(plain['records']),len(batch['records']))
        self.assertEqual(len(batch['contrasts']),2)
        R.validate_training_result(m,b,batch,58400,2000)
        for c in batch['contrasts']:
            self.assertEqual(c['teacher_game']['continuation_rng_fingerprint'],c['alternative_game']['continuation_rng_fingerprint'])
            for game in (c['teacher_game'],c['alternative_game']):
                self.assertTrue(game['terminal']);self.assertEqual(sum(game['scores']),0)
        packet=F._packet(batch)
        def check(value):
            if isinstance(value,dict):
                self.assertFalse(set(value)&{'env','wall','hands','snapshot','rng_state'})
                for v in value.values():check(v)
            elif isinstance(value,list):
                for v in value:check(v)
        check(packet)

    def test_reservoir_is_uniform_without_replacement(self):
        from training import counterfactual_runner as R
        counts=[0]*10;rng=random.Random(612004)
        for _ in range(3000):
            selected=[]
            for seen in range(1,11):R.reservoir_offer(selected,seen-1,seen,2,rng)
            self.assertEqual(len(set(selected)),2)
            for index in selected:counts[index]+=1
        self.assertTrue(all(520<c<680 for c in counts),counts)

    def test_branch_restores_same_policy_rng_and_retains_past_events(self):
        from training import counterfactual_runner as R
        from training.environment import BloodBattleEnv
        from training.fast_shanten import offline_acceleration
        m=self.fixture();env=BloodBattleEnv(58403)
        # A prior public event only exercises whole-round label absorption here.
        env.events.append({'type':'hu','winner':1,'from':0,'zimo':False,'value':1})
        state=random.Random(765431).getstate();snapshot={'seed':58403,'env':env,'rng_state':state,'steps':0,'stats':{},'teacher':env.legal_actions()[0]}
        original=random.Random.setstate;seen=[]
        def restore(instance,value):
            if value==state:seen.append(value)
            return original(instance,value)
        with offline_acceleration(),patch.object(random.Random,'setstate',restore):
            a=R.run_branch(snapshot,env.legal_actions()[0],m,0,2000)
            b=R.run_branch(snapshot,env.legal_actions()[1],m,0,2000)
        self.assertEqual(len(seen),2);self.assertGreaterEqual(a['dealin'][0],1);self.assertGreaterEqual(b['dealin'][0],1)
        self.assertEqual(a['continuation_rng_fingerprint'],b['continuation_rng_fingerprint'])
        self.assertEqual(a['seed'],58403);self.assertEqual(b['seed'],58403)
        with offline_acceleration(),self.assertRaisesRegex(ValueError,'actor|turn'):
            R.run_branch(snapshot,env.legal_actions()[0],m,3,2000)

    def test_only_original_game_updates_duals_and_branch_labels_are_checked(self):
        from training import counterfactual_runner as R,constraint_objective as C
        m=self.fixture();game,batch=R.play_game(58400,m,0,training=True,collect_branches=True)
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',return_value=(58400,game,batch,None)),patch.object(C,'update',wraps=C.update) as update:
            new=R.train(episodes=1,seed_start=58400,workers=1,batch_size=1,output=Path(d)/'m.json')
            self.assertEqual(new['training']['episodes'],1);self.assertEqual(new['constraints']['updates'],1)
            self.assertEqual(update.call_count,1);self.assertEqual(update.call_args.args[1],[game])
            self.assertEqual(new['training']['last_run']['branch_games_generated'],4)
        broken=copy.deepcopy(batch);broken['contrasts'][0]['alternative_outcome'][0]^=1
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',return_value=(58400,game,broken,None)):
            new=R.train(episodes=1,seed_start=58400,workers=1,batch_size=1,output=Path(d)/'m.json')
            self.assertEqual(new['training']['episodes'],0);self.assertEqual(new['constraints']['updates'],0)
            self.assertNotIn('optimizer_state',new);self.assertTrue(new['training']['last_run']['errors'])
            self.assertEqual(new['training']['train_seeds'],[58400])

    def test_failed_conversion_attempt_keeps_parent_and_attempted_seeds(self):
        from training import counterfactual_runner as R,proximal_policy as E
        from training.rules import RulesConfig
        m=E.new_model(RulesConfig().fingerprint());m['training'].update(source_sha256='a'*64,episodes=512,train_seeds=[57700])
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',return_value=(58400,None,None,'test failure')):
            path=Path(d)/'old.json';E.save_model(m,path)
            new=R.train(episodes=1,seed_start=58400,workers=1,pretrained=path,output=Path(d)/'new.json')
            self.assertEqual(new['training']['episodes'],0);self.assertEqual(new['training']['train_seeds'],[57700,58400])

    def test_source_covers_acceleration_policy_and_runner(self):
        from training import counterfactual_runner as R
        before=R.source_fingerprint();original=Path.read_bytes
        for name in ('fast_shanten.py','counterfactual_policy.py','counterfactual_runner.py'):
            def changed(path):return original(path)+(b'\n# changed' if path.name==name else b'')
            with self.subTest(name=name),patch.object(Path,'read_bytes',changed):self.assertNotEqual(before,R.source_fingerprint())

    def test_fresh_paired_evaluation_excludes_exposed_seeds_and_uses_main_games(self):
        from training import counterfactual_runner as R,counterfactual_policy as P
        m=self.fixture();m['training']['source_sha256']=R.source_fingerprint()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.json';P.save_model(m,path)
            with self.assertRaisesRegex(ValueError,'historical|exposed'):
                R.evaluate(path,pairs=1,seed_start=1001700,workers=1,output=Path(d)/'bad.json')
            e=R.evaluate(path,pairs=1,seed_start=1001800,workers=1,output=Path(d)/'e.json')
            self.assertTrue(e['valid']);self.assertEqual(e['candidate']['complete_games'],2)
            self.assertEqual(e['candidate_kind'],'offline_counterfactual_action_v6')
            self.assertEqual(e['assessment']['games'],2);self.assertFalse(e['assessment']['real_game_verification'])


if __name__=='__main__':unittest.main()

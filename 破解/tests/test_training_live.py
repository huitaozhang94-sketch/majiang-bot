"""Tests for live-rule on-policy collection and batched residual training."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from training.runner import train_live, live_baseline_action
from training.policy import new_model, save_model
from training.environment import tile

class LiveTrainingTests(unittest.TestCase):
    def _cycle_fixture(self, root):
        import json
        from training import registry
        from training.runner import baseline_source_tree_sha256
        model=new_model('cycle-rules');model['training'].update(episodes=100,train_seeds=[1,2],last_run={'errors':[]})
        save_model(model,root/'old-model.json')
        pairs=[{'seed':1000000+i,'valid':True,'delta':1.,'games':[
            {'seed':1000000+i,'terminal':True,'scores':s} for s in ([1,0,-1,0],[0,1,-1,0])]} for i in range(100)]
        report={'model_fingerprint':model['fingerprint'],'rules_fingerprint':'cycle-rules',
            'baseline_kind':'live_rules','baseline_revision':registry.current_revision(),'candidate_kind':'live_rules_with_rl',
            'baseline_source_tree_sha256':baseline_source_tree_sha256('live'),
            'valid':True,'errors':[],'train_seed_overlap':False,'complete_pairs':100,
            'pairs':pairs,'seeds':[x['seed'] for x in pairs],'ci95':[1.,1.],'mean_net_difference':1.}
        profile={'certified':True,'rules_fingerprint':'cycle-rules','evidence':['unit-test-only'],
            'match':{'ruleset':'sichuan','room':'TEST','room_options':{},'overrides':{}}}
        old_profile=root/'profile-cycle-rules.json'
        old_profile.write_text(json.dumps(profile),encoding='utf8')
        (root/'old-evaluation.json').write_text(json.dumps(report),encoding='utf8')
        registry.promote(root,'old-model.json','old-evaluation.json',old_profile.name)
        def training(**kwargs):save_model(model,kwargs['output']);return model
        def evaluation(**kwargs):Path(kwargs['output']).write_text(json.dumps(report),encoding='utf8');return report
        return profile,old_profile,training,evaluation

    def test_failed_cycle_promotion_preserves_active_profile(self):
        import json,sys
        from training import cycle,registry
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);profile,old_profile,training,evaluation=self._cycle_fixture(root)
            manifest=(root/'active.json').read_bytes();old_bytes=old_profile.read_bytes()
            profile['certified']=False;source=root/'new-profile.json';source.write_text(json.dumps(profile),encoding='utf8')
            with patch.object(sys,'argv',['cycle','--training','shape','--output-dir',tmp,'--profile',str(source)]), patch.object(cycle,'train',side_effect=training), patch.object(cycle,'evaluate',side_effect=evaluation):
                cycle.main()
            self.assertEqual((root/'active.json').read_bytes(),manifest)
            self.assertEqual(old_profile.read_bytes(),old_bytes)
            body={'ruleset':'sichuan','room':'TEST','state':{},'overrides':{}}
            self.assertEqual(registry.load_active(root,body)['rules_fingerprint'],'cycle-rules')

    def test_experiment_registry_promotion_does_not_claim_live_activation(self):
        import json,sys,hashlib
        from training import cycle,registry
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);profile,source,training,evaluation=self._cycle_fixture(root)
            content=json.dumps(profile,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
            (root/('profile-'+hashlib.sha256(content).hexdigest()+'.json')).write_bytes(content)
            with patch.object(sys,'argv',['cycle','--training','shape','--output-dir',tmp,'--profile',str(source)]), patch.object(cycle,'train',side_effect=training), patch.object(cycle,'evaluate',side_effect=evaluation):
                cycle.main()
            result=json.loads((root/'last_cycle.json').read_text(encoding='utf8'))
            self.assertFalse(result['activated'])
            self.assertTrue(result['registry_promoted'])
            manifest=json.loads((root/'active.json').read_text(encoding='utf8'))
            profile_bytes=(root/manifest['profile_file']).read_bytes()
            self.assertEqual(manifest['profile_file'],'profile-'+hashlib.sha256(profile_bytes).hexdigest()+'.json')
            self.assertEqual(registry.load_active(root,{'ruleset':'sichuan','room':'TEST','state':{},'overrides':{}})['rules_fingerprint'],'cycle-rules')

    def test_conflicting_content_addressed_profile_is_never_overwritten(self):
        import json,sys,hashlib
        from training import cycle
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);profile,source,training,evaluation=self._cycle_fixture(root)
            content=json.dumps(profile,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')
            target=root/('profile-'+hashlib.sha256(content).hexdigest()+'.json');target.write_bytes(b'corrupt-existing-content')
            manifest=(root/'active.json').read_bytes()
            with patch.object(sys,'argv',['cycle','--training','shape','--output-dir',tmp,'--profile',str(source)]), patch.object(cycle,'train',side_effect=training), patch.object(cycle,'evaluate',side_effect=evaluation):
                cycle.main()
            self.assertEqual(target.read_bytes(),b'corrupt-existing-content')
            self.assertEqual((root/'active.json').read_bytes(),manifest)
            result=json.loads((root/'last_cycle.json').read_text(encoding='utf8'))
            self.assertFalse(result['registry_promoted'])
            self.assertIn('refusing overwrite',result['reason'])

    def test_private_training_context_forwarded(self):
        import random,sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
        from srv import decider as C
        trajectory=[];stats={};rng=random.Random(4);model=new_model('rules')
        obs={'state':{'hand':[tile(0)]},'available':['discard']}
        actions=[{'type':'discard','tile':0}]
        with patch.object(C,'_decide_state',return_value={'action_type':'discard','tile_label':'Tile(wan,1)'}) as decide:
            live_baseline_action(obs,actions,model=model,training_rng=rng,trajectory=trajectory,stats=stats)
        context=decide.call_args.kwargs['rl_context']
        self.assertIs(context['_training_rng'],rng)
        self.assertIs(context['_trajectory'],trajectory)
        self.assertIs(context['_stats'],stats)

    def test_batch_mean_gradient_and_frozen_weights(self):
        captures=[]
        def episode(task):
            seed,model,*_=task;captures.append(copy.deepcopy(model['weights']))
            x=[[1.]+[0.]*(len(model['weights'])-1),[0.]*len(model['weights'])]
            return seed,{'scores':[32*(seed+1)]*4,'policy_stats':{'ranked':1}},[(x,0,[.5,.5])],None
        with tempfile.TemporaryDirectory() as tmp, patch('training.runner._train_live_episode',side_effect=episode), patch('training.runner.baseline_revision',return_value='fixed'):
            result=train_live(episodes=2,batch_size=2,workers=1,learning_rate=.1,output=Path(tmp)/'model.json')
        self.assertEqual(captures[0],captures[1])
        self.assertAlmostEqual(result['weights'][0],.075)
        self.assertEqual(result['training']['episodes'],2)
        self.assertEqual(result['training']['last_run']['policy_stats']['ranked'],2)

    def test_failed_batch_never_updates(self):
        def episode(task):
            seed,model,*_=task
            return (seed,None,None,'truncated') if seed else (seed,{'scores':[32]*4,'policy_stats':{}},[],None)
        with tempfile.TemporaryDirectory() as tmp, patch('training.runner._train_live_episode',side_effect=episode), patch('training.runner.baseline_revision',return_value='fixed'):
            result=train_live(episodes=2,batch_size=2,workers=1,output=Path(tmp)/'model.json')
        self.assertEqual(result['training']['episodes'],0)
        self.assertEqual(result['weights'],[0.]*len(result['weights']))
        self.assertTrue(result['training']['last_run']['errors'])
        self.assertEqual(result['training']['train_seeds'],[0,1])

    def test_legacy_resume_rejected(self):
        from training.environment import BloodBattleEnv
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'legacy.json';save_model(new_model(BloodBattleEnv().rules_fingerprint),path)
            with self.assertRaisesRegex(ValueError,'new output directory'):
                train_live(episodes=1,workers=1,resume=path,output=Path(tmp)/'result.json')

    def test_cycle_defaults_live_and_rejects_implicit_legacy_resume(self):
        import json,sys
        from training import cycle
        from training.environment import BloodBattleEnv
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'legacy.json';save_model(new_model(BloodBattleEnv().rules_fingerprint),path)
            (Path(tmp)/'last_cycle.json').write_text(json.dumps({'model_file':path.name}))
            with patch.object(sys,'argv',['cycle','--output-dir',tmp]), self.assertRaisesRegex(ValueError,'new output directory'):
                cycle.main()

    def test_residual_cannot_use_shape_training_or_evaluation(self):
        from training.policy import new_residual_model
        from training.runner import train,evaluate
        from training.environment import BloodBattleEnv
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'residual.json';save_model(new_residual_model(BloodBattleEnv().rules_fingerprint),path)
            with self.assertRaisesRegex(ValueError,'train-live'):
                train(episodes=1,resume=path,output=Path(tmp)/'result.json')
            with self.assertRaisesRegex(ValueError,'live baseline'):
                evaluate(model_path=path,pairs=1,baseline='shape',output=Path(tmp)/'result.json')

if __name__=='__main__':unittest.main()

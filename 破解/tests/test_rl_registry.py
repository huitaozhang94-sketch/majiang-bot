import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

class RegistryTests(unittest.TestCase):
    def test_profile_change_counts_allow_zero_residual_with_real_policy_changes(self):
        from training.policy import new_residual_model,save_model
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,e,_=self.bundle(root)
            model=new_residual_model('test-rules');model['decision_profile']='win_safety_v1';save_model(model,root/'candidate.json')
            e['model_fingerprint']=model['fingerprint']
            e['candidate_policy_stats']={'profile_compared':200,'profile_changed':1}
            for pair in e['pairs']:
                for game in pair['games']:game['policy_stats']={'profile_compared':1,'profile_changed':0}
            e['pairs'][0]['games'][0]['policy_stats']['profile_changed']=1
            (root/'evaluation.json').write_text(json.dumps(e),encoding='utf8')
            self.registry.promote(root,'candidate.json','evaluation.json','profile.json')
            e['candidate_policy_stats']['profile_changed']=2
            (root/'evaluation.json').write_text(json.dumps(e),encoding='utf8')
            with self.assertRaises(ValueError):self.registry.promote(root,'candidate.json','evaluation.json','profile.json')

    def setUp(self):
        self.assertTrue(Path('training/registry.py').exists(), 'model deployment gate missing')
        from training import registry
        self.registry=registry

    def bundle(self, root):
        from training.policy import new_model,save_model
        from training.runner import baseline_source_tree_sha256
        model=new_model('test-rules');model['training']['episodes']=100
        model['training']['train_seeds']=[1,2]
        save_model(model,root/'candidate.json')
        pairs=[{'seed':1000+i,'valid':True,'delta':1.0,
                'games':[{'seed':1000+i,'terminal':True,'scores':s} for s in ([1,0,-1,0],[0,1,-1,0])]}
               for i in range(100)]
        evaluation={'model_fingerprint':model['fingerprint'],'rules_fingerprint':'test-rules',
            'baseline_kind':'live_rules','baseline_revision':self.registry.current_revision(),'candidate_kind':'live_rules_with_rl',
            'baseline_source_tree_sha256':baseline_source_tree_sha256('live'),
            'valid':True,'errors':[],'train_seed_overlap':False,'complete_pairs':100,
            'pairs':pairs,'seeds':[p['seed'] for p in pairs],'ci95':[1.,1.],
            'mean_net_difference':1.}
        profile={'certified':True,'rules_fingerprint':'test-rules','evidence':['unit-test-only'],
                 'match':{'ruleset':'sichuan','room':'TEST','room_options':{'test':1},'overrides':{}}}
        (root/'evaluation.json').write_text(json.dumps(evaluation),encoding='utf8')
        (root/'profile.json').write_text(json.dumps(profile),encoding='utf8')
        return model,evaluation,profile

    def test_stale_or_missing_simulator_source_hash_cannot_be_promoted(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,evaluation,_=self.bundle(root)
            for value in (None, '0'*64):
                bad=dict(evaluation)
                if value is None:bad.pop('baseline_source_tree_sha256')
                else:bad['baseline_source_tree_sha256']=value
                (root/'evaluation.json').write_text(json.dumps(bad),encoding='utf8')
                with self.subTest(value=value),self.assertRaisesRegex(ValueError,'source.*changed|source.*missing'):
                    self.registry.promote(root,'candidate.json','evaluation.json','profile.json')

    def test_simulator_change_after_promotion_invalidates_active_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.bundle(root)
            self.registry.promote(root,'candidate.json','evaluation.json','profile.json')
            with patch('training.runner.baseline_source_tree_sha256',return_value='0'*64):
                with self.assertRaisesRegex(ValueError,'source.*changed'):
                    self.registry.load_active(root,{'ruleset':'sichuan','room':'TEST','overrides':{},'state':{'room_options':{'test':1}}})

    def test_unknown_room_never_promoted(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,e,p=self.bundle(root);p['certified']=False
            (root/'profile.json').write_text(json.dumps(p),encoding='utf8')
            with self.assertRaises(ValueError):self.registry.promote(root,'candidate.json','evaluation.json','profile.json')
            self.assertFalse((root/'active.json').exists())

    def test_promotion_requires_independent_positive_sufficient_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,e,_=self.bundle(root)
            for patch in ({'ci95':[-1,2]}, {'complete_pairs':2}, {'errors':['bad']},
                          {'model_fingerprint':'wrong'}, {'seeds':[1]*100}, {'baseline_kind':'frozen_public_shape'},
                          {'candidate_kind':'standalone_ranker'}, {'mean_net_difference':float('nan')},
                          {'baseline_revision':'outdated'}, {'pairs':[1]*100}):
                bad=dict(e,**patch);(root/'evaluation.json').write_text(json.dumps(bad),encoding='utf8')
                with self.subTest(patch=patch),self.assertRaises(ValueError):
                    self.registry.promote(root,'candidate.json','evaluation.json','profile.json')

    def test_certified_matching_bundle_loads_but_tamper_and_room_change_fail(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.bundle(root)
            self.registry.promote(root,'candidate.json','evaluation.json','profile.json')
            body={'ruleset':'sichuan','room':'TEST','overrides':{},'state':{'room_options':{'test':1}}}
            self.assertEqual(self.registry.load_active(root,body)['rules_fingerprint'],'test-rules')
            with self.assertRaises(ValueError):self.registry.load_active(root,dict(body,room='OTHER'))
            (root/'evaluation.json').write_text('{}',encoding='utf8')
            with self.assertRaises(ValueError):self.registry.load_active(root,body)

    def test_bundle_paths_cannot_escape_directory(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):self.registry.promote(Path(d),'../other.json','x','y')

    def test_residual_promotion_requires_actual_changes_not_timing_noise(self):
        from training.policy import new_residual_model,save_model
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,e,_=self.bundle(root)
            model=new_residual_model('test-rules');save_model(model,root/'candidate.json')
            e['model_fingerprint']=model['fingerprint']
            e['candidate_policy_stats']={'ranked':200,'changed':0,'protected':0}
            for pair in e['pairs']:
                for game in pair['games']:game['policy_stats']={'ranked':1,'changed':0,'protected':0}
            (root/'evaluation.json').write_text(json.dumps(e),encoding='utf8')
            with self.assertRaises(ValueError):
                self.registry.promote(root,'candidate.json','evaluation.json','profile.json')
            e['pairs'][0]['games'][0]['policy_stats']['changed']=1
            e['candidate_policy_stats']['changed']=1
            (root/'evaluation.json').write_text(json.dumps(e),encoding='utf8')
            self.registry.promote(root,'candidate.json','evaluation.json','profile.json')

if __name__=='__main__':unittest.main()

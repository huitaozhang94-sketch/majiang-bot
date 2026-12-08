import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np


class NormalizedCandidateTests(unittest.TestCase):
    def fixture(self):
        from tests.test_candidate_policy import CandidatePolicyTests
        return CandidatePolicyTests().fixture()

    def test_large_state_path_does_not_suppress_action_sensitivity(self):
        from training import candidate_policy as P,full_policy as F
        obs,actions=self.fixture();model=P.new_model('rules',hidden=8,normalize_actor=True)
        model['params']['actor_state']*=1000;model['params']['actor_out'][:]=.2
        _,_,r=P.distribution(model,obs,actions,0)
        _,_,h,_=F._forward(model,r['state'],r['actions'],0,r['allowed'],r['prior'])
        plain=copy.deepcopy(model);plain['actor_core']='plain'
        _,_,old,_=F._forward(plain,r['state'],r['actions'],0,r['allowed'],r['prior'])
        self.assertLess(float((np.abs(h)>np.tanh(3)).mean()),float((np.abs(old)>np.tanh(3)).mean()))
        self.assertGreater(float(np.ptp(h@model['params']['actor_out'])),100*float(np.ptp(old@model['params']['actor_out']))+1e-5)

    def test_normalized_and_centered_backward_all_branches(self):
        from training import candidate_policy as P
        obs,actions=self.fixture();model=P.new_model('rules',hidden=4,normalize_actor=True)
        model['params']['actor_out'][:]=[.1,-.08,.04,.12];model['params']['value_out'][:]=.03
        _,values,r=P.distribution(model,obs,actions,0);r['chosen']=1
        model['constraints'].update(hu_weight=1.7,dealin_weight=.8)
        _,values,r=P.distribution(model,obs,actions,0);r['chosen']=1
        g=P.gradients(model,[([r],1,0)]);adv=1.7*(1-values[0])+.8*values[1];eps=1e-5
        for key in model['params']:
            coord=(0,)*model['params'][key].ndim
            if key in ('actor_state','value_state'):coord=(int(np.flatnonzero(r['state'])[0]),0)
            if key=='actor_action':coord=(P.BASE_DIM+P.EXTRA_FEATURES.index('live_outs'),0)
            old=model['params'][key][coord]
            def loss(w):
                model['params'][key][coord]=w
                p,v,_=P.distribution(model,obs,actions,0)
                return -adv*np.log(p[1])-.5*(np.log(v[0])+np.log(1-v[1]))
            with self.subTest(parameter=key):
                numerical=(loss(old+eps)-loss(old-eps))/(2*eps);model['params'][key][coord]=old
                self.assertAlmostEqual(g[key][coord],numerical,places=6)

    def test_conversion_preserves_event_heads_targets_and_exposure(self):
        from training import candidate_policy as P
        base=P.new_model('rules');base['training'].update(episodes=512,train_seeds=[4,5],source_sha256='a'*64)
        base['constraints']['updates']=32;base['params']['actor_out'][:]=.3
        new=P.from_candidate_pretrained(base)
        self.assertEqual(new['schema'],P.NORMALIZED_VERSION)
        self.assertEqual(new['training']['episodes'],0);self.assertEqual(new['training']['pretraining']['episodes'],512)
        self.assertEqual(new['training']['train_seeds'],[4,5])
        self.assertGreaterEqual(new['training']['evaluation_seed_floor'],1001600)
        np.testing.assert_array_equal(new['params']['value_out'],base['params']['value_out'])
        self.assertTrue((new['params']['actor_out']==0).all());self.assertNotIn('optimizer_state',new)
        self.assertEqual(new['constraints']['target_hu_rate'],.9);self.assertEqual(new['constraints']['updates'],0)

    def test_v4_checkpoint_schema_and_initial_teacher(self):
        from training import candidate_policy as P
        obs,actions=self.fixture();m=P.new_model('rules',normalize_actor=True)
        p,_,r=P.distribution(m,obs,actions,0);self.assertEqual(int(p.argmax()),0)
        r['chosen']=0;P.update(m,[([r],1,0)])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.json';P.save_model(m,path);loaded=P.load_model(path,'rules')
            self.assertEqual(P.fingerprint(m),P.fingerprint(loaded))
            loaded['actor_core']='plain';P.save_model(loaded,path)
            with self.assertRaisesRegex(ValueError,'actor|schema'):P.load_model(path,'rules')

    def test_normalized_actor_runs_complete_public_game(self):
        from training import candidate_policy as P,constraint_runner as R
        from training.rules import RulesConfig
        game,records=R.play_game(57000,P.new_model(RulesConfig().fingerprint(),normalize_actor=True),0,training=True)
        self.assertTrue(game['terminal']);self.assertEqual(sum(game['scores']),0)
        self.assertTrue(records);self.assertTrue(all(r['actions'].shape[1]==P.ACTION_DIM for r in records))

    def test_runner_explicit_normalized_conversion_preserves_exposure(self):
        from training import candidate_policy as P,constraint_runner as R
        from training.rules import RulesConfig
        base=P.new_model(RulesConfig().fingerprint());base['training'].update(episodes=512,train_seeds=[56400],source_sha256='a'*64)
        seen=[]
        def episode(task):
            seed,model,_=task;seen.append(model['schema']);return seed,None,None,'test failure'
        with tempfile.TemporaryDirectory() as d,patch.object(R,'_episode',side_effect=episode):
            path=Path(d)/'base.json';P.save_model(base,path)
            model=R.train(episodes=1,seed_start=57000,workers=1,pretrained=path,normalize_actor=True,output=Path(d)/'new.json')
            self.assertEqual(seen,[P.NORMALIZED_VERSION]);self.assertEqual(model['training']['train_seeds'],[56400,57000])
            self.assertEqual(model['training']['episodes'],0)


if __name__=='__main__':unittest.main()

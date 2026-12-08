import copy
from pathlib import Path
import random
import tempfile
import unittest
import numpy as np


class ConstraintPolicyTests(unittest.TestCase):
    def api(self):
        from training import constraint_policy
        return constraint_policy

    def state(self):
        from training.environment import BloodBattleEnv
        obs=BloodBattleEnv(61).observe();obs['state']['stage']='dingque'
        return obs,[{'type':'dingque','suit':s} for s in range(3)]

    def test_binary_heads_learn_distinct_event_targets(self):
        P=self.api();obs,actions=self.state();m=P.new_model('rules',hidden=8)
        _,start,_=P.distribution(m,obs,actions,0)
        for _ in range(25):
            _,_,r=P.distribution(m,obs,actions,0);r['chosen']=0
            P.update(m,[([r],1,0)],learning_rate=.02)
        _,end,_=P.distribution(m,obs,actions,0)
        self.assertGreater(end[0],start[0]);self.assertLess(end[1],start[1])
        self.assertTrue(np.all((end>=0)&(end<=1)))

    def test_all_actor_and_bce_gradient_branches_match_finite_difference(self):
        P=self.api();obs,actions=self.state();m=P.new_model('rules',hidden=4)
        m['params']['actor_out'][:]=.07;m['params']['value_out'][:]=.08
        m['constraints'].update(hu_weight=2.3,dealin_weight=.7)
        _,_,r=P.distribution(m,obs,actions,0);r['chosen']=1
        grads=P.gradients(m,[([r],1,0)]);adv=2.3*(1-r['value'][0])+.7*r['value'][1];eps=1e-5
        for name in m['params']:
            coord=(0,)*m['params'][name].ndim
            if name in ('actor_state','value_state'):coord=(int(np.flatnonzero(r['state'])[0]),0)
            if name=='actor_action':coord=(int(np.ptp(r['actions'],axis=0).argmax()),0)
            old=m['params'][name][coord]
            def loss(w):
                m['params'][name][coord]=w
                probs,values,_=P.distribution(m,obs,actions,0)
                return -adv*np.log(probs[1])-.5*(np.log(values[0])+np.log(1-values[1]))
            with self.subTest(parameter=name):
                numerical=(loss(old+eps)-loss(old-eps))/(2*eps)
                m['params'][name][coord]=old
                self.assertAlmostEqual(grads[name][coord],numerical,places=6)

    def test_changed_duals_reject_batch_without_partial_parameter_update(self):
        P=self.api();obs,actions=self.state();m=P.new_model('rules')
        _,_,r=P.distribution(m,obs,actions,0);r['chosen']=0
        m['constraints']['hu_weight']+=.2;before=P.fingerprint(m)
        with self.assertRaisesRegex(ValueError,'frozen|dual'):P.update(m,[([r],1,0)])
        self.assertEqual(before,P.fingerprint(m))

    def test_pretraining_conversion_preserves_actor_and_records_exposure(self):
        P=self.api();from training import full_policy as F
        old=F.new_model('rules',hidden=8);old['params']['actor_out'][:]=.04
        old['training'].update(episodes=1280,train_seeds=[3,4,5],source_sha256='a'*64,reward='legacy weighted reward')
        m=P.from_pretrained(old);obs,actions=self.state()
        self.assertEqual(m['training']['episodes'],0)
        self.assertEqual(m['training']['pretraining']['episodes'],1280)
        self.assertEqual(m['training']['train_seeds'],[3,4,5])
        self.assertEqual(m['training']['pretraining']['model_fingerprint'],F.fingerprint(old))
        self.assertNotIn('optimizer_state',m)
        p,_,_=P.distribution(m,obs,actions,0);q,_,_=F.distribution(old,obs,actions,0)
        np.testing.assert_array_equal(p,q)

    def test_checkpoint_retains_adam_and_duals_for_exact_resume(self):
        P=self.api();obs,actions=self.state();m=P.new_model('rules',hidden=8)
        def step(model):
            _,_,r=P.distribution(model,obs,actions,0);r['chosen']=1
            P.update(model,[([r],1,0)],learning_rate=.01)
        step(m);m['constraints']['hu_weight']=1.3
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'model.json';P.save_model(m,path);loaded=P.load_model(path,'rules')
            step(m);step(loaded)
            self.assertEqual(P.fingerprint(m),P.fingerprint(loaded))

    def test_public_input_isolation_and_legal_win_mask(self):
        P=self.api();obs,actions=self.state();m=P.new_model('rules')
        p,v,_=P.distribution(m,obs,actions,0)
        obs['state'].update(hands=[[0]*13]*4,wall=[0]*30,future_draws=[1,2])
        q,w,_=P.distribution(m,obs,actions,0)
        np.testing.assert_array_equal(p,q);np.testing.assert_array_equal(v,w)
        idx,_=P.choose(m,obs,[{'type':'guo'},{'type':'hu'}],0,random.Random(1),training=True)
        self.assertEqual(idx,1)


if __name__=='__main__':unittest.main()

import copy
import json
from pathlib import Path
import random
import tempfile
import unittest
import numpy as np


class FullPolicyTests(unittest.TestCase):
    def api(self):
        from training import full_policy
        return full_policy

    def fixture(self):
        from training.environment import BloodBattleEnv
        env=BloodBattleEnv(123)
        return env.observe(),env.legal_actions()

    def test_encoder_ignores_concealed_extras_and_preserves_discard_order(self):
        F=self.api();obs,actions=self.fixture()
        first=F.encode_state(obs)
        obs['state'].update(hands=[[1]*13]*4,wall=list(range(27)),future_draws=[3,4])
        np.testing.assert_array_equal(first,F.encode_state(obs))
        obs['state']['discards'][1]=[{'suit':0,'rank':1},{'suit':0,'rank':2}]
        before=F.encode_state(obs)
        obs['state']['discards'][1].reverse()
        self.assertFalse(np.array_equal(before,F.encode_state(obs)))
        self.assertEqual(before.shape,(F.STATE_DIM,))
        self.assertTrue(np.isfinite(before).all())

    def test_every_opening_and_call_action_has_distinct_finite_features(self):
        F=self.api();obs,actions=self.fixture()
        vectors=[F.encode_action(obs,a) for a in actions]
        self.assertEqual(len({v.tobytes() for v in vectors}),len(actions))
        self.assertTrue(all(v.shape==(F.ACTION_DIM,) and np.isfinite(v).all() for v in vectors))
        obs['state']['hand']=[0,0,0,1,2,3,4,5,6,9,10,11,12]
        obs['state']['stage']='meld_response'
        choices=[{'type':'peng','tile':0},{'type':'gang','tile':0,'kind':'ming'},{'type':'guo'}]
        self.assertEqual(len({F.encode_action(obs,a).tobytes() for a in choices}),3)

    def test_zero_actor_keeps_teacher_and_never_selects_outside_legal_actions(self):
        F=self.api();obs,actions=self.fixture();m=F.new_model('rules',seed=2)
        probs,value,record=F.distribution(m,obs,actions,teacher_index=len(actions)-1)
        self.assertEqual(int(probs.argmax()),len(actions)-1)
        self.assertAlmostEqual(float(probs.sum()),1)
        self.assertGreater(float(probs.min()),0)
        for n in range(20):
            idx,_=F.choose(m,obs,actions,len(actions)-1,random.Random(n),training=True)
            self.assertIn(idx,range(len(actions)))

    def test_always_accepts_legal_win_and_rejects_unknown_actions(self):
        F=self.api();obs,_=self.fixture();m=F.new_model('rules')
        actions=[{'type':'guo'},{'type':'hu'}]
        probs,_,_=F.distribution(m,obs,actions,0)
        np.testing.assert_array_equal(probs,[0.,1.])
        with self.assertRaises(ValueError):F.encode_action(obs,{'type':'cheat'})

    def test_advantage_update_learns_non_teacher_and_critic_return(self):
        F=self.api();obs,_=self.fixture();obs['state']['stage']='dingque'
        actions=[{'type':'dingque','suit':s} for s in range(3)]
        m=F.new_model('rules',seed=3);p0,v0,r=F.distribution(m,obs,actions,0)
        for _ in range(40):
            _,_,r=F.distribution(m,obs,actions,0);r['chosen']=1
            F.update(m,[([r],2.)],learning_rate=.08)
        p1,v1,_=F.distribution(m,obs,actions,0)
        self.assertGreater(p1[1],p0[1])
        self.assertLess(abs(v1-2),abs(v0-2))

    def test_policy_gradient_matches_finite_difference(self):
        F=self.api();obs,_=self.fixture();obs['state']['stage']='dingque'
        actions=[{'type':'dingque','suit':s} for s in range(3)]
        m=F.new_model('rules',seed=4);m['params']['actor_out'][:]=.03
        _,_,r=F.distribution(m,obs,actions,0);r['chosen']=1
        grads=F.gradients(m,[([r],1.7)])
        old=m['params']['actor_out'][0];eps=1e-5
        def loss(w):
            m['params']['actor_out'][0]=w
            probs,_,_=F.distribution(m,obs,actions,0)
            return -(1.7-r['value'])*np.log(probs[1])
        numerical=(loss(old+eps)-loss(old-eps))/(2*eps)
        m['params']['actor_out'][0]=old
        self.assertAlmostEqual(grads['actor_out'][0],numerical,places=6)

    def test_all_gradient_branches_match_finite_differences(self):
        F=self.api();obs,_=self.fixture();obs['state']['stage']='dingque'
        actions=[{'type':'dingque','suit':s} for s in range(3)]
        m=F.new_model('rules',seed=7,hidden=4)
        m['params']['actor_out'][:]=.07;m['params']['value_out'][:]=.08
        _,_,r=F.distribution(m,obs,actions,0);r['chosen']=2;target=1.2
        grads=F.gradients(m,[([r],target)]);eps=1e-5
        for name in m['params']:
            coord=(0,)*m['params'][name].ndim
            if name in ('actor_state','value_state'):coord=(int(np.flatnonzero(r['state'])[0]),0)
            elif name=='actor_action':coord=(int(np.ptp(r['actions'],axis=0).argmax()),0)
            old=m['params'][name][coord]
            def loss(w):
                m['params'][name][coord]=w
                probs,value,_=F.distribution(m,obs,actions,0)
                return -(target-r['value'])*np.log(probs[2])+.25*(value-target)**2
            with self.subTest(parameter=name):
                numerical=(loss(old+eps)-loss(old-eps))/(2*eps)
                m['params'][name][coord]=old
                self.assertAlmostEqual(grads[name][coord],numerical,places=6)

    def test_relative_seat_encoding_is_rotation_invariant(self):
        F=self.api();obs,_=self.fixture();s=obs['state'];s['pending_source']=2
        s['won_players']=[1];s['scores']=[1,2,3,-6]
        s['discards'][2]=[1,3,5]
        before=F.encode_state(obs);rotated=copy.deepcopy(obs);r=rotated['state']
        for key in ('discards','opponent_melds','opponent_meld_kinds','dingque_suits','scores'):
            r[key]=s[key][-1:]+s[key][:-1]
        r['my_index']=1;r['pending_source']=3;r['won_players']=[2]
        np.testing.assert_array_equal(before,F.encode_state(rotated))

    def test_json_round_trip_and_rules_mismatch(self):
        F=self.api();m=F.new_model('rules')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'model.json';F.save_model(m,p)
            loaded=F.load_model(p,'rules')
            for k,v in m['params'].items():np.testing.assert_array_equal(v,loaded['params'][k])
            with self.assertRaises(ValueError):F.load_model(p,'other')
            raw=json.loads(p.read_text());raw['params']['actor_out'][0]=float('nan')
            p.write_text(json.dumps(raw))
            with self.assertRaises(ValueError):F.load_model(p,'rules')

    def test_adam_learns_choice_and_checkpoint_preserves_optimizer_state(self):
        F=self.api();obs,_=self.fixture();obs['state']['stage']='dingque'
        actions=[{'type':'dingque','suit':s} for s in range(3)]
        m=F.new_model('rules',seed=11);p0,_,_=F.distribution(m,obs,actions,0)
        def advance(model):
            _,_,good=F.distribution(model,obs,actions,0);good['chosen']=1
            _,_,bad=F.distribution(model,obs,actions,0);bad['chosen']=0
            F.update(model,[([good],2.),([bad],0.)],learning_rate=.03,optimizer='adam')
        for _ in range(10):advance(m)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'checkpoint.json';F.save_model(m,path);resumed=F.load_model(path,'rules')
            for _ in range(10):advance(m);advance(resumed)
            for k in m['params']:np.testing.assert_allclose(m['params'][k],resumed['params'][k],rtol=0,atol=1e-12)
        p1,_,_=F.distribution(m,obs,actions,0)
        self.assertGreater(p1[1],p0[1])
        self.assertEqual(int(p1.argmax()),1)


if __name__=='__main__':unittest.main()

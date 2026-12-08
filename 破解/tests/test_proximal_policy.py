import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np


class ProximalPolicyTests(unittest.TestCase):
    def fixture(self):
        from tests.test_candidate_policy import CandidatePolicyTests
        from training import proximal_policy as P
        obs,actions=CandidatePolicyTests().fixture()
        m=P.new_model('rules',hidden=4)
        m['params']['actor_out'][:]=[.1,-.08,.04,.12]
        m['params']['value_out'][:]=.03
        _,_,r=P.distribution(m,obs,actions,0);r['chosen']=1
        return m,obs,actions,r

    def test_clipping_both_signs_and_bad_changes_keep_gradient(self):
        from training import proximal_policy as P
        for hu,dealin,ratio,clipped in ((1,0,1.3,True),(0,1,.7,True),(1,0,.7,False),(0,1,1.3,False)):
            with self.subTest(hu=hu,dealin=dealin,ratio=ratio):
                m,obs,actions,r=self.fixture();q=r['probs'].copy();old=q.copy()
                old[1]=q[1]/ratio
                remaining=np.arange(len(q))!=1;old[remaining]*=(1-old[1])/old[remaining].sum()
                r['probs']=old
                loss,g,stats=P.loss_and_gradients(m,[([r],hu,dealin)])
                self.assertTrue(np.isfinite(loss));self.assertEqual(stats['clip_fraction'],int(clipped))
                norm=sum(float((g[k]*g[k]).sum()) for k in ('actor_state','actor_action','actor_bias','actor_out'))
                if clipped:self.assertEqual(norm,0)
                else:self.assertGreater(norm,1e-8)

    def test_first_epoch_matches_normalized_v4_gradient(self):
        from training import proximal_policy as P,constraint_policy as C
        m,_,_,r=self.fixture();_,actual,_=P.loss_and_gradients(m,[([r],1,0)])
        expected=C.gradients(m,[([r],1,0)])
        for key in actual:np.testing.assert_allclose(actual[key],expected[key],rtol=1e-11,atol=1e-12)

    def test_finite_difference_of_clipped_objective_and_event_heads(self):
        from training import proximal_policy as P,candidate_policy as D
        m,_,_,r=self.fixture();episodes=[([r],1,0)]
        _,g,_=P.loss_and_gradients(m,episodes);eps=1e-5
        for key in m['params']:
            coord=(0,)*m['params'][key].ndim
            if key in ('actor_state','value_state'):coord=(int(np.flatnonzero(r['state'])[0]),0)
            if key=='actor_action':coord=(D.BASE_DIM+D.EXTRA_FEATURES.index('live_outs'),0)
            old=m['params'][key][coord]
            def loss(value):
                m['params'][key][coord]=value
                return P.loss_and_gradients(m,episodes)[0]
            with self.subTest(parameter=key):
                numerical=(loss(old+eps)-loss(old-eps))/(2*eps);m['params'][key][coord]=old
                self.assertAlmostEqual(g[key][coord],numerical,places=6)

    def test_multi_epoch_reuses_old_policy_and_updates_events(self):
        from training import proximal_policy as P
        m,obs,actions,r=self.fixture();before=copy.deepcopy(r);old=m['params']['value_out'].copy()
        m['proximal']['target_kl']=1
        p0=P.distribution(m,obs,actions,0)[0][1]
        P.update(m,[([r],1,0)],learning_rate=.0001)
        self.assertEqual(m['optimizer_state']['step'],8)
        self.assertEqual(m['training']['last_optimizer_update']['epochs'],8)
        self.assertGreater(P.distribution(m,obs,actions,0)[0][1],p0)
        self.assertGreater(float(np.linalg.norm(m['params']['value_out']-old)),0)
        np.testing.assert_array_equal(r['probs'],before['probs']);np.testing.assert_array_equal(r['value'],before['value'])

    def test_exact_categorical_kl_stops_additional_epochs(self):
        from training import proximal_policy as P
        m,_,_,r=self.fixture();m['proximal']['target_kl']=1e-8
        P.update(m,[([r],1,0)],learning_rate=.1)
        report=m['training']['last_optimizer_update']
        self.assertEqual(report['epochs'],1);self.assertTrue(report['stopped_by_kl'])
        self.assertGreater(report['mean_kl'],1e-8)

    def test_late_failure_and_stale_inputs_never_mutate_model(self):
        from training import proximal_policy as P,full_policy as F
        m,_,_,r=self.fixture();before=P.fingerprint(m);original=F.apply_gradients;calls=[]
        def fail_second(*args,**kwargs):
            calls.append(1)
            if len(calls)==2:raise ValueError('late optimizer failure')
            return original(*args,**kwargs)
        with patch.object(F,'apply_gradients',side_effect=fail_second):
            with self.assertRaisesRegex(ValueError,'late optimizer'):P.update(m,[([r],1,0)],learning_rate=.0001)
        self.assertEqual(P.fingerprint(m),before)
        r['value'][0]+=.1
        with self.assertRaisesRegex(ValueError,'frozen|stale'):P.update(m,[([r],1,0)])
        self.assertEqual(P.fingerprint(m),before)

    def test_conversion_checkpoint_and_parent_policy_equivalence(self):
        from training import proximal_policy as P,candidate_policy as D
        from tests.test_candidate_policy import CandidatePolicyTests
        obs,actions=CandidatePolicyTests().fixture();base=D.new_model('rules',normalize_actor=True)
        base['params']['actor_out'][:]=.1
        base['training'].update(source_sha256='a'*64,episodes=512,train_seeds=[57000,57001])
        base['constraints']['updates']=32
        m=P.from_pretrained(base)
        np.testing.assert_array_equal(P.distribution(m,obs,actions,0)[0],D.distribution(base,obs,actions,0)[0])
        self.assertEqual(m['training']['episodes'],0);self.assertEqual(m['constraints']['updates'],0)
        self.assertEqual(m['training']['pretraining']['episodes'],512);self.assertEqual(m['training']['train_seeds'],[57000,57001])
        self.assertGreaterEqual(m['training']['evaluation_seed_floor'],1001700);self.assertNotIn('optimizer_state',m)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.json';P.save_model(m,path);loaded=P.load_model(path,'rules')
            self.assertEqual(P.fingerprint(m),P.fingerprint(loaded))
            loaded['proximal']['epochs']=0;P.save_model(loaded,path)
            with self.assertRaises(ValueError):P.load_model(path,'rules')

    def test_win_mask_public_isolation_and_invalid_selected_action(self):
        from training import proximal_policy as P
        m,obs,_,_=self.fixture();actions=[{'type':'guo'},{'type':'hu'}]
        p,v,r=P.distribution(m,obs,actions,0);np.testing.assert_array_equal(p,[0,1])
        altered=copy.deepcopy(obs);altered['opponent_hands']=[['secret']];altered['wall']=['future']
        np.testing.assert_array_equal(P.distribution(m,altered,actions,0)[0],p)
        r['chosen']=0;before=P.fingerprint(m)
        with self.assertRaises(ValueError):P.update(m,[([r],1,0)])
        self.assertEqual(P.fingerprint(m),before)


if __name__=='__main__':unittest.main()

import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np


class CounterfactualPolicyTests(unittest.TestCase):
    def fixture(self,teacher_outcome=(0,1),alternative_outcome=(1,0),alternative=1):
        from tests.test_candidate_policy import CandidatePolicyTests
        from training import counterfactual_policy as P
        obs,actions=CandidatePolicyTests().fixture();m=P.new_model('rules',hidden=4)
        m['counterfactual']['states_per_game']=1
        m['params']['actor_out'][:]=[.1,-.08,.04,.12];m['params']['value_out'][:]=.03
        _,_,r=P.distribution(m,obs,actions,0);r['chosen']=0
        q=P.proposal_probabilities(r['probs'],r['allowed'],r['teacher'])
        batch={'records':[copy.deepcopy(r) for _ in range(5)],'hu':1,'dealin':0,'eligible_states':5,
            'contrasts':[{'record_index':0,'alternative':alternative,'proposal_probability':float(q[alternative]),
                'teacher_outcome':list(teacher_outcome),'alternative_outcome':list(alternative_outcome)}]}
        return m,obs,actions,batch

    def test_proposal_keeps_all_alternatives_positive_and_masks_teacher(self):
        from training import counterfactual_policy as P
        q=P.proposal_probabilities(np.array([.6,.3,.1]),np.ones(3,dtype=bool),0)
        np.testing.assert_allclose(q,[0,.625,.375]);self.assertEqual(float(q.sum()),1)
        self.assertTrue((q[1:]>0).all())
        q=P.proposal_probabilities(np.array([0.,1.,0.]),np.array([False,True,False]),1)
        np.testing.assert_array_equal(q,[0,0,0])

    def test_proposal_weighted_gradient_equals_full_action_expectation(self):
        from training import counterfactual_policy as P
        m,obs,actions,b=self.fixture();r=b['records'][0]
        q=P.proposal_probabilities(r['probs'],r['allowed'],r['teacher'])
        outcomes=[(0,1),(1,0),(0,0)];expected={k:np.zeros_like(v) for k,v in m['params'].items()}
        for j in (1,2):
            bj=copy.deepcopy(b);bj['contrasts'][0].update(alternative=j,proposal_probability=float(q[j]),alternative_outcome=list(outcomes[j]))
            _,g,_=P.loss_and_gradients(m,[bj])
            for key in expected:expected[key]+=q[j]*g[key]
        eps=1e-5
        for key in ('actor_state','actor_action','actor_bias','actor_out'):
            coord=(0,)*m['params'][key].ndim
            if key=='actor_state':coord=(int(np.flatnonzero(r['state'])[0]),0)
            old=m['params'][key][coord]
            def objective(v):
                m['params'][key][coord]=v;p,_,_=P.distribution(m,obs,actions,0)
                return -5*float(p@np.array([-1.,1.,0.]))
            with self.subTest(parameter=key):
                numerical=(objective(old+eps)-objective(old-eps))/(2*eps);m['params'][key][coord]=old
                self.assertAlmostEqual(expected[key][coord],numerical,places=6)

    def test_all_actor_and_original_event_head_gradients(self):
        from training import counterfactual_policy as P,candidate_policy as D
        m,_,_,b=self.fixture();_,g,_=P.loss_and_gradients(m,[b]);eps=1e-5;r=b['records'][0]
        for key in m['params']:
            coord=(0,)*m['params'][key].ndim
            if key in ('actor_state','value_state'):coord=(int(np.flatnonzero(r['state'])[0]),0)
            if key=='actor_action':coord=(D.BASE_DIM+D.EXTRA_FEATURES.index('live_outs'),0)
            old=m['params'][key][coord]
            def objective(v):
                m['params'][key][coord]=v;return P.loss_and_gradients(m,[b])[0]
            with self.subTest(parameter=key):
                numerical=(objective(old+eps)-objective(old-eps))/(2*eps);m['params'][key][coord]=old
                self.assertAlmostEqual(g[key][coord],numerical,places=6)

    def test_both_clip_signs_and_worsening_ratios(self):
        from training import counterfactual_policy as P
        for positive,ratio,clipped in ((True,1.3,True),(False,.7,True),(True,.7,False),(False,1.3,False)):
            m,_,_,b=self.fixture(teacher_outcome=(0,1) if positive else (1,0),alternative_outcome=(1,0) if positive else (0,1))
            for r in b['records']:
                old=r['probs'].copy();old[1]/=ratio;other=np.arange(len(old))!=1
                old[other]*=(1-old[1])/old[other].sum();r['probs']=old
            r=b['records'][0];b['contrasts'][0]['proposal_probability']=float(P.proposal_probabilities(r['probs'],r['allowed'],0)[1])
            _,g,stats=P.loss_and_gradients(m,[b]);norm=sum(float((v*v).sum()) for k,v in g.items() if k.startswith('actor_'))
            self.assertEqual(stats['clip_fraction'],int(clipped))
            if clipped:self.assertEqual(norm,0)
            else:self.assertGreater(norm,1e-8)

    def test_equal_absorbed_dealin_has_no_spurious_actor_penalty(self):
        from training import counterfactual_policy as P
        m,_,_,b=self.fixture(teacher_outcome=(0,1),alternative_outcome=(0,1))
        _,g,stats=P.loss_and_gradients(m,[b])
        self.assertEqual(sum(float((v*v).sum()) for k,v in g.items() if k.startswith('actor_')),0)
        self.assertGreater(float(np.linalg.norm(g['value_out'])),0)
        self.assertEqual(stats['nonzero_contrasts'],0)

    def test_multi_epoch_reference_and_late_failure_are_atomic(self):
        from training import counterfactual_policy as P,full_policy as F
        m,obs,actions,b=self.fixture();before=P.fingerprint(m);original=F.apply_gradients;calls=[]
        def fail_second(*args,**kwargs):
            calls.append(1)
            if len(calls)==2:raise ValueError('late contrast failure')
            return original(*args,**kwargs)
        with patch.object(F,'apply_gradients',side_effect=fail_second):
            with self.assertRaisesRegex(ValueError,'late contrast'):P.update(m,[b],learning_rate=.0001)
        self.assertEqual(P.fingerprint(m),before)
        old=b['records'][0]['probs'].copy();p0=P.distribution(m,obs,actions,0)[0][1]
        P.update(m,[b],learning_rate=.0001)
        self.assertEqual(m['optimizer_state']['step'],8);self.assertGreater(P.distribution(m,obs,actions,0)[0][1],p0)
        np.testing.assert_array_equal(b['records'][0]['probs'],old)

    def test_invalid_proposal_and_reservoir_count_cannot_update(self):
        from training import counterfactual_policy as P
        m,_,_,b=self.fixture();before=P.fingerprint(m)
        b['contrasts'][0]['proposal_probability']=.001
        with self.assertRaisesRegex(ValueError,'proposal'):P.update(m,[b])
        self.assertEqual(P.fingerprint(m),before)
        m,_,_,b=self.fixture();b['eligible_states']=6
        with self.assertRaisesRegex(ValueError,'eligible|reservoir'):P.update(m,[b])

    def test_conversion_roundtrip_public_and_legal_win(self):
        from training import counterfactual_policy as P,proximal_policy as E
        m,obs,actions,_=self.fixture();base=E.new_model('rules',hidden=4)
        base['params']['actor_out'][:]=.1;base['training'].update(source_sha256='a'*64,episodes=512,train_seeds=[57700]);base['constraints']['updates']=32
        new=P.from_pretrained(base)
        np.testing.assert_array_equal(P.distribution(new,obs,actions,0)[0],E.distribution(base,obs,actions,0)[0])
        self.assertEqual(new['training']['episodes'],0);self.assertEqual(new['constraints']['updates'],0)
        self.assertEqual(new['training']['pretraining']['episodes'],512);self.assertEqual(new['training']['train_seeds'],[57700])
        self.assertGreaterEqual(new['training']['evaluation_seed_floor'],1001800);self.assertNotIn('optimizer_state',new)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'m.json';P.save_model(new,path);self.assertEqual(P.fingerprint(new),P.fingerprint(P.load_model(path,'rules')))
        win=[{'type':'guo'},{'type':'hu'}];p=P.distribution(new,obs,win,1)[0];np.testing.assert_array_equal(p,[0,1])
        changed=copy.deepcopy(obs);changed['wall']=['future'];changed['opponent_hands']=[['secret']]
        np.testing.assert_array_equal(P.distribution(new,changed,actions,0)[0],P.distribution(new,obs,actions,0)[0])


if __name__=='__main__':unittest.main()

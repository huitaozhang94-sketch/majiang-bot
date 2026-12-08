import copy
import math
import random
import tempfile
import unittest
from pathlib import Path
from training.policy import (new_model, save_model, load_model, probabilities,
    reinforce_update, choose_action, extract_features, model_fingerprint)
from training.runner import summarize_pairs

OBS = {'state': {'hand': [0,1,2,3,4,5,9,10,11,18,18,20,22,24],
                 'melds': [], 'discards': [[],[],[],[]], 'remaining_tiles': 40}}
ACTIONS = [{'type':'discard','tile':x} for x in sorted(set(OBS['state']['hand']))]

class PolicyTests(unittest.TestCase):
    def test_positive_reward_increases_likelihood(self):
        model = new_model('rules')
        model['weights'] = [0.] * len(model['weights'])
        x = [[1.] + [0.]*(len(model['weights'])-1), [-1.] + [0.]*(len(model['weights'])-1)]
        p = probabilities(model, x)
        reinforce_update(model, [(x, 0, p)], 3., .1)
        self.assertGreater(probabilities(model,x)[0], p[0])
    def test_repro_and_hu_priority(self):
        model = new_model('rules')
        self.assertEqual(choose_action(OBS,ACTIONS,model,random.Random(7),False),
                         choose_action(OBS,ACTIONS,model,random.Random(7),False))
        self.assertEqual(choose_action(OBS,ACTIONS+[{'type':'hu'}],model), {'type':'hu'})
    def test_hidden_fields_do_not_change_features(self):
        other = copy.deepcopy(OBS)
        other['state']['opponent_hands'] = [[26]*13]*3
        other['state']['wall'] = [0]*50
        self.assertEqual(extract_features(OBS,ACTIONS[0]), extract_features(other,ACTIONS[0]))
    def test_roundtrip_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'model.json'
            model=new_model('rules')
            save_model(model,p)
            self.assertEqual(load_model(p,'rules')['weights'],model['weights'])
            with self.assertRaises(ValueError): load_model(p,'other')
            import json
            for value in (float('nan'), float('inf'), '1'):
                bad=copy.deepcopy(model); bad['weights'][0]=value
                bad['fingerprint']=model_fingerprint(bad)
                p.write_text(json.dumps(bad),encoding='utf-8')
                with self.assertRaises(ValueError): load_model(p)
            p.write_text('{',encoding='utf-8')
            with self.assertRaises(ValueError): load_model(p)
    def test_fingerprint_detects_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'model.json'; model=new_model('rules'); save_model(model,p)
            import json
            body=json.loads(p.read_text());body['weights'][0]+=.1;p.write_text(json.dumps(body))
            with self.assertRaises(ValueError): load_model(p)
    def test_pair_arithmetic(self):
        summary=summarize_pairs([{'valid': True,'delta': 4.}, {'valid': True,'delta': -2.},
                                 {'valid': False,'delta': 999.}])
        self.assertEqual(summary['valid_pairs'],2)
        self.assertEqual(summary['mean_paired_net_score_delta'],1.)
        self.assertEqual(summary['failed_pairs'],1)
        self.assertIsNone(summary['promotion_approved'])

class WireAndRunnerTests(unittest.TestCase):
    def test_own_melds_simulator_wire_equivalence(self):
        from training.policy import FEATURE_VERSION
        obs=copy.deepcopy(OBS)
        obs['state'].update(my_index=1,melds=[[6,6,6]],opponent_melds=[[],[[6,6,6]],[[12,12,12]],[]])
        wire=copy.deepcopy(obs)
        wire['state']['opponent_melds']={'0':[], '2':[{'type':'peng','tiles':[12,12,12]}], '3':[]}
        self.assertEqual(extract_features(obs,ACTIONS[0]),extract_features(wire,ACTIONS[0]))
        self.assertEqual(FEATURE_VERSION,'public-discard-v2')

    def test_live_candidate_injects_actual_ranker_and_preserves_win(self):
        import sys
        from unittest.mock import patch
        from training.runner import live_baseline_action
        from training.environment import tile
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'srv'))
        from srv import decider as C
        hand=[0,1,2,3,4,5,7,8,18,19,21,22,24,25]
        obs={'state':{'hand':[tile(t) for t in hand],'melds':[], 'discards':[[],[],[],[]],
            'opponent_melds':[[],[],[],[]],'dingque':1,'dingque_suits':[1,1,1,1],
            'my_index':0,'is_my_turn':True,'remaining_tiles':40},'available':['discard']}
        actions=[{'type':'discard','tile':t} for t in sorted(set(hand))]
        model=new_model('rules')
        with patch.object(C.RL,'choose',wraps=C.RL.choose) as choose:
            self.assertIn(live_baseline_action(obs,actions,model=model),actions)
            self.assertTrue(choose.called)
            self.assertIs(choose.call_args.args[0]['model'],model)
            self.assertTrue(choose.call_args.args[0]['status']['used'])
        win=[0,1,2,3,4,5,6,7,8,18,18,18,19,19]
        obs['state']['hand']=[tile(t) for t in win];obs['available']=['zimo','discard']
        actions=[{'type':'zimo'}]+[{'type':'discard','tile':t} for t in sorted(set(win))]
        with patch.object(C.RL,'choose',wraps=C.RL.choose) as choose:
            self.assertEqual(live_baseline_action(obs,actions,model=model),{'type':'zimo'})
            self.assertFalse(choose.called)
        obs['state'].update(hand=[tile(t) for t in win[:-1]],is_my_turn=False,current_tile=tile(19),pending_source=1)
        obs['available']=['hu','guo']
        with patch.object(C.RL,'choose',wraps=C.RL.choose) as choose:
            self.assertEqual(live_baseline_action(obs,[{'type':'hu'},{'type':'guo'}],model=model),{'type':'hu'})
            self.assertFalse(choose.called)

    def test_parallel_shape_pairs_match_serial(self):
        from training.runner import evaluate,baseline_revision
        from training.environment import BloodBattleEnv
        from srv.license_server import _source_revision
        self.assertEqual(baseline_revision('live'),_source_revision())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'model.json';save_model(new_model(BloodBattleEnv().rules_fingerprint),p)
            a=evaluate(model_path=p,pairs=2,workers=1,output=Path(tmp)/'a.json')
            b=evaluate(model_path=p,pairs=2,workers=2,output=Path(tmp)/'b.json')
            for field in ('pairs','candidate','baseline','ci95','mean_net_difference'):
                self.assertEqual(a[field],b[field])

    def test_live_action_mapping_and_strict_failure(self):
        from training.runner import map_live_action
        self.assertEqual(map_live_action({'action_type':'dingquewan'},[{'type':'dingque','suit':0}]), {'type':'dingque','suit':0})
        action={'type':'gang','tile':9,'kind':'an'}
        self.assertEqual(map_live_action({'action_type':'gang','tile_label':'Tile(tong,1)'},[action]),action)
        exchange={'type':'huanpai','tiles':[0,1,2]}
        self.assertEqual(map_live_action({'action_type':'huanpai','huanpai_tiles':['Tile(wan,3)','Tile(wan,1)','Tile(wan,2)']},[exchange]),exchange)
        for response in ({'action_type':'wait'},{'action_type':'discard','tile_label':'Tile(tiao,9)'},{'action_type':'gang','tile_label':'Tile(tong,1)'}):
            with self.assertRaises(ValueError):map_live_action(response,ACTIONS)
        with self.assertRaises(ValueError):map_live_action({'action_type':'gang','tile_label':'Tile(tong,1)'},[action,{'type':'gang','tile':9,'kind':'bu'}])

    def test_wire_string_suits_and_seat_maps(self):
        obs=copy.deepcopy(OBS)
        obs['state']['hand']=[{'suit':['wan','tong','tiao'][t//9],'rank':t%9+1} for t in OBS['state']['hand']]
        obs['state']['discards']={'0':[], '1':[{'suit':'wan','rank':1}]}
        self.assertGreater(extract_features(obs,ACTIONS[0])[4],0)
    def test_nonfinite_public_input_rejected(self):
        obs=copy.deepcopy(OBS);obs['state']['remaining_tiles']=float('nan')
        with self.assertRaises(ValueError):extract_features(obs,ACTIONS[0])
    def test_nonfinite_metadata_rejected(self):
        from training.policy import validate_model
        model=new_model('rules');model['training']['reward_scale']=float('nan');model['fingerprint']=model_fingerprint(model)
        with self.assertRaises(ValueError):validate_model(model)
    def test_actual_train_resume_evaluation_and_leak_guard(self):
        from training.runner import train,evaluate
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'candidate.json'
            model=train(episodes=3,output=path)
            self.assertEqual(model['training']['episodes'],3)
            self.assertTrue(model['training']['last_run']['weights_changed'])
            model=train(episodes=1,seed_start=3,output=path,resume=path)
            self.assertEqual(model['training']['episodes'],4)
            replay=train(episodes=4,output=Path(tmp)/'replay.json')
            self.assertEqual(model['weights'],replay['weights'])
            with self.assertRaises(ValueError):evaluate(model_path=path,pairs=1,seed_start=3,output=Path(tmp)/'bad.json')
            result=evaluate(model_path=path,pairs=2,seed_start=1000,output=Path(tmp)/'eval.json')
            self.assertTrue(result['valid']);self.assertEqual(result['complete_pairs'],2)
            for pair in result['pairs']:
                self.assertEqual(pair['games'][0]['seed'],pair['games'][1]['seed'])
                for game in pair['games']:self.assertEqual(sum(game['scores']),0)
    def test_truncated_games_excluded(self):
        from training.runner import evaluate
        from training.environment import BloodBattleEnv
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'model.json';save_model(new_model(BloodBattleEnv().rules_fingerprint),p)
            result=evaluate(model_path=p,pairs=1,max_steps=1,output=Path(tmp)/'eval.json')
            self.assertFalse(result['valid']);self.assertEqual(result['complete_pairs'],0)
            self.assertEqual(result['candidate']['complete_games'],0)

if __name__=='__main__': unittest.main()

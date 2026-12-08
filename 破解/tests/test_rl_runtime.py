import copy
import json
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine')]
import decider as C
import rl_runtime as R
from training.policy import new_model

class RuntimeTests(unittest.TestCase):
    def body(self):
        return {'use_rl':True,'ruleset':'sichuan','room':'UNKNOWN',
                'state':{'hand':[{'suit':c//9,'rank':c%9+1} for c in C.E.parse_hand('123456789万12578筒')],
                         'melds':[],'my_index':0,'dingque_suit':2,'is_my_turn':True,'remaining_tiles':30},
                'available':['discard']}
    def test_missing_approved_model_keeps_rules_action_and_explains(self):
        with tempfile.TemporaryDirectory() as d,patch.object(R,'MODEL_DIR',Path(d)):
            body=self.body();saved=copy.deepcopy(body)
            answer=C.decide_state(body)
            plain=C.decide_state(dict(body,use_rl=False))
            self.assertEqual(answer['tile_label'],plain['tile_label'])
            self.assertEqual(answer['analysis']['rl']['state'],'fallback')
            self.assertIn('暂无通过验证',answer['analysis']['explanation'])
            self.assertEqual(body,saved)
    def test_off_never_loads_registry(self):
        with patch('training.registry.load_active',side_effect=AssertionError('must not load')):
            C.decide_state(dict(self.body(),use_rl=False))
    def test_injected_validated_model_ranks_only_legal_candidates(self):
        body=self.body()
        body['state']['hand']=[{'suit':c//9,'rank':c%9+1} for c in C.E.parse_hand('12345689万124578条')]
        body['state']['dingque_suit']=1
        with patch('training.registry.load_active',return_value=new_model('unit-test')):
            result=C.decide_state(body)
        self.assertTrue(result['analysis']['rl']['used'])
        self.assertIn(result['tile_label'],[o['tile'] for o in result['analysis']['decision_candidates']])
        self.assertIn('训练模型',result['analysis']['explanation'])
    def test_explicit_special_route_preserves_rules_action(self):
        body=self.body();plain=C.decide_state(dict(body,use_rl=False))
        self.assertEqual(plain['analysis']['route'],'SPECIAL')
        with patch('training.registry.load_active',return_value=new_model('unit-test')):
            result=C.decide_state(body)
        self.assertEqual(result['tile_label'],plain['tile_label'])
        self.assertFalse(result['analysis']['rl']['used'])
        self.assertIn('保留当前牌型路线或防守出法',result['analysis']['explanation'])
    def test_hu_priority_with_model_enabled(self):
        body=self.body();body['state']['hand']=[{'suit':c//9,'rank':c%9+1} for c in C.E.parse_hand('123456789万12355筒')]
        with patch('training.registry.load_active',return_value=new_model('unit-test')),patch.object(R,'choose',side_effect=AssertionError('must hu')):
            self.assertEqual(C.decide_state(body)['action_type'],'zimo')
    def test_inference_failure_falls_back(self):
        context={'model':new_model('unit-test'),'status':{'requested':True,'used':False}}
        with patch('training.policy.choose_action',return_value={'type':'discard','tile':26}):
            self.assertEqual(R.choose(context,self.body(),[0,1],0),0)
        self.assertEqual(context['status']['state'],'fallback')

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine')]
import decider as C
import advice_text as A


class AdviceExplanation(unittest.TestCase):
    def test_sequence_explanation_uses_public_inventory_without_claiming_hidden_hand(self):
        response = {'action_type': 'discard', 'tile_label': 'Tile(wan,5)', 'analysis': {
            'shanten': 0, 'opponents': {1: {'tenpai': .5, 'sequence_evidence': {
                'candidates': {'4': {'possible': [{'sequence': '3-4-5万',
                                'companions': ['3万', '4万'], 'unseen': [2, 1]}]}}}}}}}
        text = A.describe({'state': {}}, response)
        self.assertIn('3-4-5万', text)
        self.assertIn('暗手未知', text)
        self.assertNotIn('已经有', text)

    def test_not_ready_risk_tradeoff_does_not_claim_ready(self):
        response = {'action_type': 'discard', 'tile_label': 'Tile(tiao,6)',
                    'analysis': {'shanten': 1, 'decision_candidates': [
                        {'tile': 'Tile(tiao,6)', 'window_attack': .1, 'loss_pressure': .1},
                        {'tile': 'Tile(tong,2)', 'window_attack': .2, 'loss_pressure': .3}]}}
        text = A.describe({'state': {}}, response)
        self.assertNotIn('保留听牌', text)
        self.assertIn('兼顾成牌进度', text)
        response['analysis']['defensive_escape'] = True
        text = A.describe({'state': {}}, response)
        self.assertIn('主动退一向听', text)
        self.assertNotIn('保持当前成牌进度', text)

    def test_real_flush_advice_explains_reason_and_alternative(self):
        source = ROOT / 'diagnostics/20261113-live-0121/first_auto_discard_2tong.json'
        body = json.loads(source.read_text(encoding='utf8'))['record']['body']
        answer = C.decide_state(body)
        text = answer.get('analysis', {}).get('explanation', '')
        self.assertIn('保留12张筒', text)
        self.assertIn('备选', text)
        self.assertEqual(answer['tile_label'], 'Tile(tiao,8)')
        # Corrected whole-hand fan values make 6tiao the strongest attack
        # alternative (.18262 vs .14003 for 2tong), so explain that comparison.
        candidates = {c['tile']: c for c in answer['analysis']['decision_candidates']}
        self.assertGreater(candidates['Tile(tiao,6)']['window_attack'],
                           candidates['Tile(tong,2)']['window_attack'])
        self.assertIn('备选：6条', text)
        self.assertIn('风险：', text)
        self.assertNotIn('Tile(', text)
        self.assertLessEqual(len(text), 480)

    def test_wait_reason_is_visible_and_does_not_describe_an_action(self):
        answer = C.decide_state({'state': {}, 'available': []})
        text = answer.get('analysis', {}).get('explanation', '')
        self.assertIn('等待', text)
        self.assertIn('没有可执行动作', text)
        self.assertEqual(answer['action_type'], 'wait')

    def test_forced_lack_is_explained_as_rule(self):
        rows = [json.loads(x) for x in (ROOT / 'diagnostics/20261113-live-0108/decisions.jsonl').read_text(encoding='utf8').splitlines()]
        body = next(r['body'] for r in rows if r['ts'].endswith('01:10:08'))
        answer = C.decide_state(body)
        text = answer.get('analysis', {}).get('explanation', '')
        self.assertIn('定缺', text)
        self.assertIn('先打', text)
        self.assertEqual(answer['tile_label'], 'Tile(tong,5)')


if __name__ == '__main__':
    unittest.main()

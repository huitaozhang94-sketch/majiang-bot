import sys
import unittest
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / 'srv')]
import advice_text as A

class ChanceExplanation(unittest.TestCase):
    def test_ready_chance_is_conditional_self_draw_not_win_rate(self):
        lines = A.chance_lines({'selected': {'shanten': 0, 'draw_horizon': 4,
            'self_draw_chance': .125, 'live_outs': 3, 'unseen_pool': 80}})
        text = '\n'.join(lines)
        self.assertIn('12.5%', text)
        self.assertIn('不含他人放炮', text)
        self.assertIn('听口不变', text)

    def test_not_ready_never_calls_improvement_hu_probability(self):
        text = '\n'.join(A.chance_lines({'selected': {'shanten': 1,
            'draw_horizon': 4, 'improvement_chance': .25, 'live_outs': 20, 'unseen_pool': 80}}))
        self.assertIn('25.0%', text)
        self.assertIn('不是胡牌率', text)

    def test_no_draw_and_unknown_are_not_invented_probability(self):
        zero = '\n'.join(A.chance_lines({'selected': {'shanten': 0,
            'draw_horizon': 0, 'self_draw_chance': 0, 'live_outs': 3, 'unseen_pool': 80}}))
        self.assertIn('没有完整轮转', zero)
        unknown = '\n'.join(A.chance_lines({'selected': {'shanten': 0,
            'draw_horizon': None, 'self_draw_chance': None}}))
        self.assertIn('余牌未知', unknown)

if __name__ == '__main__': unittest.main()

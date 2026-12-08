"""Public action history must survive calls, unlike the physical table river."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from training.environment import BloodBattleEnv, tile
from training.policy import new_model, validate_model
from training.rules import RulesConfig
from training.runner import live_baseline_action


class PublicHistoryTests(unittest.TestCase):
    def call_fixture(self, count):
        from tests.test_training_environment import BranchTests
        return BranchTests().fixture([[0], [0] * count, [], []])

    def test_claims_keep_discard_history_but_remove_physical_river_tile(self):
        for kind, count in [('peng', 2), ('gang', 3)]:
            with self.subTest(kind=kind):
                env = self.call_fixture(count)
                env.step({'type': 'discard', 'tile': 0})
                action = {'type': kind, 'tile': 0}
                if kind == 'gang': action['kind'] = 'ming'
                env.step(action)
                state = env.observe()['state']
                self.assertEqual(state['discards'][0], [tile(0)])
                self.assertEqual(state['river'], [])
                self.assertEqual(state['opponent_melds'][1], [[tile(0)] * (count + 1)])
                env.assert_invariants()
                state['discards'][0].clear()
                self.assertEqual(env.observe()['state']['discards'][0], [tile(0)])

    def test_adapter_preserves_explicit_river_and_full_ordered_history(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'srv'))
        from srv import decider
        obs = {'state': {'my_index': 0, 'hand': [tile(5)],
                        'discards': [[tile(0), tile(1)], [], [], []],
                        'river': [tile(1)]}, 'available': ['discard']}
        before = copy.deepcopy(obs)
        actions = [{'type': 'discard', 'tile': 5}]
        with patch.object(decider, 'decide_state', return_value={
                'action_type': 'discard', 'tile_label': 'Tile(wan,6)'}) as decide:
            live_baseline_action(obs, actions)
        state = decide.call_args.args[0]['state']
        self.assertEqual(state['discards']['0'], [tile(0), tile(1)])
        self.assertEqual(state['river'], [tile(1)])
        self.assertEqual(obs, before)

    def test_legacy_observation_model_cannot_resume_under_corrected_contract(self):
        old_rules = RulesConfig().to_dict()
        old_rules.pop('observation', None)
        old_fp = hashlib.sha256(json.dumps(old_rules, sort_keys=True,
                   separators=(',', ':')).encode()).hexdigest()
        with self.assertRaisesRegex(ValueError, 'rules fingerprint mismatch'):
            validate_model(new_model(old_fp), RulesConfig().fingerprint())

    def test_evaluation_source_hash_includes_simulator_observation_code(self):
        from training.runner import baseline_source_tree_sha256
        original = Path.read_bytes
        for kind in ('shape', 'live'):
            with self.subTest(kind=kind):
                before = baseline_source_tree_sha256(kind)
                def changed(path):
                    data = original(path)
                    return data + b'\n# simulated observation change\n' if path.name == 'environment.py' else data
                with patch.object(Path, 'read_bytes', changed):
                    self.assertNotEqual(before, baseline_source_tree_sha256(kind))


if __name__ == '__main__': unittest.main()

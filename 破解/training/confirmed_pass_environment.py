"""Next simulation contract, reflecting the user's explicit passed-Hu answer.

Old manifests and their no-restriction scenario are intentionally unchanged.
This factory is used explicitly by new experiments, never by old defaults.
"""
from .net_environment import NetBloodBattleEnv,NetRulesConfig

PASSED_WIN='higher_until_draw'
RULES=NetRulesConfig(passed_win=PASSED_WIN).to_dict()


def environment(seed):
    return NetBloodBattleEnv(seed,rules=RULES)

"""November 17 friend-room settlement with the native huazhu recipient limit.

The official client labels byChaHuaZhuXianZhi as a restriction to ready,
not-yet-winning recipients. Client versions 611 and 628 give the same rule.
Package hashes and indexed text are in diagnostics/20261117-huazhu-rule-evidence.
"""
from dataclasses import asdict, dataclass

from .confirmed_net_roots import ConfirmedRootEnvironment
from .confirmed_pass_environment import PASSED_WIN
from .net_environment import NetRulesConfig


@dataclass(frozen=True)
class EveningRulesConfig(NetRulesConfig):
    passed_win: str = PASSED_WIN
    huazhu_ready_only: bool = True

    def __post_init__(self):
        values = asdict(self)
        values.pop('huazhu_ready_only')
        NetRulesConfig(**values)
        if type(self.huazhu_ready_only) is not bool:
            raise ValueError('huazhu_ready_only must be an explicit boolean')


class EveningRoomEnvironment(ConfirmedRootEnvironment):
    def __init__(self, seed=0, rules=None, dealer=None):
        if rules is None:
            rules = EveningRulesConfig()
        elif isinstance(rules, dict):
            rules = EveningRulesConfig(**rules)
        if not isinstance(rules, EveningRulesConfig):
            raise ValueError('Evening environment requires explicit evening room rules')
        super().__init__(seed, rules=rules, dealer=dealer)

    def _known_room_options(self):
        options = super()._known_room_options()
        options['byChaHuaZhuXianZhi'] = int(self.rules.huazhu_ready_only)
        return options

    def observe(self, seat=None):
        observation = super().observe(seat)
        observation['room'] = '511135'
        return observation

    def _pay(self, payer, receiver, amount, reason):
        if reason == 'huazhu' and self.rules.huazhu_ready_only:
            if receiver in self.winners:
                return
            # Match the inherited terminal readiness test, including the
            # physical four-copy limit. Passed-Hu locks do not erase readiness.
            ready = any(
                self.hands[receiver].count(tile)
                + sum(meld.count(tile) for meld in self.melds[receiver]) < 4
                and self._can_hu(receiver, tile)
                for tile in range(27)
            )
            if not ready:
                return
        return super()._pay(payer, receiver, amount, reason)

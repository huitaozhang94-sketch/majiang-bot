"""Ordinary single-ron continuation for two observed friend-room rule packets."""
from dataclasses import dataclass, fields

from live_advice.evening_room_scoring import RULES_SHA256
from srv.room_rules import RULES_SHA256 as EARLIER_RULES_SHA256, fingerprint
from training.evening_room_environment import EveningRulesConfig
from training.public_response_environment import PublicResponseEnvironment


@dataclass(frozen=True)
class ObservedRonRules(EveningRulesConfig):
    ordinary_ron_draw: str | None = None

    def __post_init__(self):
        EveningRulesConfig(**{f.name: getattr(self, f.name) for f in fields(EveningRulesConfig)})
        if self.ordinary_ron_draw is None:
            mode = 'observed_single_winner' if self.huazhu_ready_only else 'observed_early_single_winner'
            object.__setattr__(self, 'ordinary_ron_draw', mode)
        if self.ordinary_ron_draw not in ('observed_single_winner', 'observed_early_single_winner',
                                          'legacy_discarder'):
            raise ValueError('unknown ordinary_ron_draw rule')

    def to_dict(self):
        packet = super().to_dict()
        if self.ordinary_ron_draw == 'legacy_discarder':
            del packet['ordinary_ron_draw']
        return packet

    def fingerprint(self):
        return fingerprint(self.to_dict())


class ObservedRonEnvironment(PublicResponseEnvironment):
    def __init__(self, seed=0, rules=None, dealer=None):
        if rules is None:
            rules = ObservedRonRules()
        elif isinstance(rules, dict):
            if 'ordinary_ron_draw' not in rules and {'profile', 'scoring', 'huazhu_ready_only'} <= rules.keys():
                rules = dict(rules, ordinary_ron_draw='legacy_discarder')
            rules = ObservedRonRules(**rules)
        if not isinstance(rules, ObservedRonRules):
            raise ValueError('Observed-ron environment requires its explicit rules')
        super().__init__(seed, rules=rules, dealer=dealer)

    def _draw_seat_after_ron(self):
        if self.pending['kind'] == 'discard' and len(self.ron_winners) == 1:
            expected = {'observed_single_winner': RULES_SHA256,
                        'observed_early_single_winner': EARLIER_RULES_SHA256}.get(self.rules.ordinary_ron_draw)
            if expected and fingerprint(self._known_room_options()) == expected:
                return self._next(self.ron_winners[0])
        return self._next(self.pending['source'])

    def _draw(self, player, replacement=False):
        # All responders and any kong-related transfers have settled by this
        # point. The base draw handles the third winner and an exhausted wall.
        if not replacement and self.stage == 'hu_response' and self.ron_winners and self.pending:
            player = self._draw_seat_after_ron()
        return super()._draw(player, replacement)

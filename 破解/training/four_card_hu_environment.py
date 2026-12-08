"""Offline scenario for the observed friend room with a mandatory late win."""

from dataclasses import dataclass

from srv.room_rules import fingerprint
from training.net_environment import NATIVE_OPTIONS
from training.observed_ron_environment import ObservedRonEnvironment, ObservedRonRules


OPTION_PACKET = dict(NATIVE_OPTIONS, byBiHuAtFourCard=1)


@dataclass(frozen=True)
class FourCardHuRules(ObservedRonRules):
    huazhu_ready_only: bool = False
    mandatory_hu_at: int = 4

    def __post_init__(self):
        super().__post_init__()
        if (self.huazhu_ready_only or self.ordinary_ron_draw != 'observed_early_single_winner'
                or type(self.mandatory_hu_at) is not int or self.mandatory_hu_at != 4):
            raise ValueError('Expected the observed four-card friend-room variant')


class FourCardHuEnvironment(ObservedRonEnvironment):
    def __init__(self, seed=0, rules=None, dealer=None):
        if isinstance(rules, dict):
            rules = FourCardHuRules(**rules)
        if rules is None:
            rules = FourCardHuRules()
        if not isinstance(rules, FourCardHuRules):
            raise ValueError('Explicit four-card room rules required')
        super().__init__(seed=seed, rules=rules, dealer=dealer)

    def _known_room_options(self):
        return dict(super()._known_room_options(), byBiHuAtFourCard=1)

    def legal_actions(self):
        actions = super().legal_actions()
        if len(self.wall) <= self.rules.mandatory_hu_at:
            winning = [action for action in actions if action['type'] in ('hu','zimo')]
            return winning or actions
        return actions

    def _draw_seat_after_ron(self):
        if (self.pending['kind'] == 'discard' and len(self.ron_winners) == 1
                and fingerprint(self._known_room_options()) == fingerprint(OPTION_PACKET)):
            return self._next(self.ron_winners[0])
        return super()._draw_seat_after_ron()

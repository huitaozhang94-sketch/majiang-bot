"""Offline continuation for rooms offering a non-lack kong before clearance."""

from collections import Counter

from .observed_ron_environment import ObservedRonEnvironment


class ObservedKongEnvironment(ObservedRonEnvironment):
    """Retain ordinary forced discards and expose the observed legal kong menu."""

    def legal_actions(self):
        actions = super().legal_actions()
        if self.terminal or self.stage != 'discard' or not self.drawn or not self.wall:
            return actions
        player = self.current_player
        lack = self.dingque[player]
        held = Counter(self.hands[player])
        if not any(tile//9 == lack for tile in held):
            return actions
        actions.extend({'type':'gang', 'tile':tile, 'kind':'an'}
                       for tile, count in sorted(held.items()) if count == 4 and tile//9 != lack)
        actions.extend({'type':'gang', 'tile':group[0], 'kind':'bu'}
                       for group in self.melds[player] if len(group)==3
                       and group[0] in held and group[0]//9 != lack)
        return actions

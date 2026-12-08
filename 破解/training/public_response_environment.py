"""Offline friend-room offers. Multiple Ron responders retain priority over a meld."""
from .public_opening_environment import PublicOpeningEnvironment


class PublicResponseEnvironment(PublicOpeningEnvironment):
    def reset(self, *args, **kwargs):
        self._deferred_meld = None
        return super().reset(*args, **kwargs)

    def _start_responses(self, source, t, kind='discard'):
        self._deferred_meld = None
        return super()._start_responses(source, t, kind)

    def legal_actions(self):
        actions = super().legal_actions()
        if self.stage != 'hu_response' or self.pending['kind'] != 'discard':
            return actions
        tile = self.pending['tile']
        player = self.current_player
        if not self._peng_response_allowed(player, tile):
            return actions
        melds = [{'type': 'peng', 'tile': tile}]
        if self.hands[player].count(tile) == 3 and self.wall:
            melds.append({'type': 'gang', 'tile': tile, 'kind': 'ming'})
        return [*actions[:-1], *melds, actions[-1]]

    def step(self, action):
        if self.stage != 'hu_response' or action.get('type') not in ('peng', 'gang'):
            return super().step(action)
        if action not in self.legal_actions():
            raise ValueError('Illegal simultaneous response')
        player = self.current_player
        self._record_passed_win(player)
        # The fourth physical copy is already in the river, so at most one
        # responder can own the two copies required for a meld.
        self._deferred_meld = (player, action.copy())
        if self.responses:
            self.current_player = self.responses.pop(0)
        else:
            self._after_hu()
        return self.observe()

    def _after_hu(self):
        deferred = self._deferred_meld
        self._deferred_meld = None
        if deferred is not None and not self.ron_winners:
            self.current_player, action = deferred
            self.stage = 'meld_response'
            return super().step(action)
        return super()._after_hu()

"""Friend-room environment with simultaneous publication of the four chosen lack suits."""
from training.evening_room_environment import EveningRoomEnvironment


class PublicOpeningEnvironment(EveningRoomEnvironment):
    def observe(self, seat=None):
        observation = super().observe(seat)
        if self.stage in ('huanpai', 'dingque'):
            viewer = self.current_player if seat is None else seat
            observation['state']['dingque_suits'] = [
                self.dingque[p] if p == viewer else None for p in range(4)
            ]
        return observation

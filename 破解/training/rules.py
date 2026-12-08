"""Explicit experimental rules, not a certification of any live room."""
from dataclasses import asdict, dataclass
import hashlib
import json

PENG_CLEARING_PROFILE='experimental-profit-win-choice-v2-peng-clearing'
OBSERVED_FRIEND_PROFILE='observed-friend-v3-dealer14-clear8'
OBSERVED_FRIEND_CLEAR16_PROFILE='observed-friend-v3-dealer14-clear16'
OBSERVED_FRIEND_PROFILES=(OBSERVED_FRIEND_PROFILE,OBSERVED_FRIEND_CLEAR16_PROFILE)

@dataclass(frozen=True)
class RulesConfig:
    profile: str = 'experimental-blood-battle-v1'
    room_certified: bool = False
    base_score: int = 1
    max_multiplier: int = 64
    zimo_mode: str = 'add_fan'
    zimo_add: int = 1
    cha_huazhu: bool = True
    cha_dajiao: bool = True
    tuishui: bool = True
    call_transfer: bool = False
    rob_kong: bool = True
    kong_bonus: bool = True
    haidi_bonus: bool = False
    menqing_bonus: bool = True
    zhongzhang_bonus: bool = True
    scoring: str = 'training-adapter-all-simples-concealed-kong-v3'
    observation: str = 'public-history-and-unclaimed-river-v2'

    def __post_init__(self):
        if self.room_certified:
            raise ValueError('Experimental simulator cannot certify live-room rules')
        if self.base_score <= 0 or self.max_multiplier < 1 or self.zimo_add < 0:
            raise ValueError('Invalid scoring limits')
        if self.zimo_mode not in ('add_fan','add_base'):
            raise ValueError('Unsupported self-draw scoring mode')
        if self.scoring not in ('training-adapter-all-simples-concealed-kong-v3','observed-friend-subset-v1'):
            raise ValueError('Unsupported scoring profile')
        if ((self.profile in OBSERVED_FRIEND_PROFILES)
                != (self.scoring=='observed-friend-subset-v1')):
            raise ValueError('Observed scoring requires its explicit observed-friend profile')
        if self.observation != 'public-history-and-unclaimed-river-v2':
            raise ValueError('Unsupported observation profile')

    def to_dict(self):
        return asdict(self)

    def fingerprint(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, separators=(',',':')).encode()).hexdigest()


@dataclass(frozen=True)
class ProfitRulesConfig(RulesConfig):
    """Explicit opt-in hypotheses. Legacy RulesConfig packets stay unchanged.

    until_draw blocks ron after declining ron or selfdraw until one's next
    actual draw (replacement draws count; peng does not). higher_until_draw
    permits strictly higher per-payer ron value before that reset. These are
    scenarios for sensitivity analysis, not claims about the user's room.
    """
    profile: str = 'experimental-profit-win-choice-v1'
    passed_win: str = 'none'
    profit_observation: str = 'public-win-offer-pass-memory-drawn-v2'

    def __post_init__(self):
        super().__post_init__()
        if self.profile not in ('experimental-profit-win-choice-v1',PENG_CLEARING_PROFILE)+OBSERVED_FRIEND_PROFILES:
            raise ValueError('Unsupported profit rule profile')
        if self.passed_win not in ('none','until_draw','higher_until_draw'):
            raise ValueError('Unsupported experimental passed-win rule')
        if self.profit_observation != 'public-win-offer-pass-memory-drawn-v2':
            raise ValueError('Unsupported profit observation contract')


def observed_friend_rules(clear_multiplier=8,passed_win='none'):
    """Observed subset with explicit unresolved Qingdui alternatives.

    Not room certification: unknown fan bits/compound families, initial-win
    bonuses and passed-win rules remain unproved. Call transfer stays disabled
    despite the native room option being enabled; that mismatch is explicit.
    No new dataclass fields are added, preserving every legacy packet/hash.
    """
    if type(clear_multiplier) is not int or clear_multiplier not in (8,16):
        raise ValueError('Observed Qingdui multiplier must be 8 or 16')
    return ProfitRulesConfig(
        profile=OBSERVED_FRIEND_PROFILE if clear_multiplier==8 else OBSERVED_FRIEND_CLEAR16_PROFILE,
        scoring='observed-friend-subset-v1',max_multiplier=32,haidi_bonus=True,
        room_certified=False,call_transfer=False,passed_win=passed_win)

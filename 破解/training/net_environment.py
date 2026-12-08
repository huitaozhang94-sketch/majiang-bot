"""Versioned net-value settlement scenarios; legacy experiments stay frozen.

Room bonuses below are supported by native payment audits and user rulings.
Multi-ron call-transfer division and passed-win restrictions remain explicit
scenario parameters, not certified facts about the room.
"""
from dataclasses import asdict,dataclass
from engine.mj_engine import calc_fan,EXTRA_FAN
from .environment import BloodBattleEnv
from .rules import ProfitRulesConfig,OBSERVED_FRIEND_CLEAR16_PROFILE

NET_PROFILE='friend-native-net-v4-20261116'
NET_SCORING='native-subset-clear16-kaixin-middle-v4'
# Public options from the frozen 21:08 native request. This does not certify
# unimplemented bonus combinations; it keeps the policy's known-room view
# consistent with the settlement contract in the default clear16 scenario.
NATIVE_OPTIONS={'byIsGps':1,'byIsYuYin':0,'byIsDaiKai':0,'byVersion':23,'byPaiShu':13,
    'byFengDing':5,'byDianGangHua':1,'byZiMoJiaBei':2,'byHuanSanZhang':1,
    'byHuJiaoZhuanYi':1,'byJiShiYu':1,'byMenQingZhongZhang':1,'byYaoJiuJiangDui':1,
    'byTianDiHu':1,'byLunZhuang':0,'byCaGua':1,'byKaErTiao':0,'byKaXinWu':1,
    'by2FenQiHu':0,'byDianPaoKePingHu':1,'byDuiDuiHu2Fan':1,'byShowLiuShui':1,
    'byHaiDiLao':1,'byJinGouDiao':1,'byDingQue':1,'bySiDui':1,'byLaiZiWanFa':0,
    'byWuLaiZiJiaFan':0,'byGuoZhuangGuoHu':0,'byChaHuaZhu':1,'byChaHuaZhuXianZhi':0,
    'byGuoPengGuoQuan':1,'byYiTiaoLong':1,'byBiHuAtFourCard':0,'byGuoShouJFKHu':1,
    'byHuJueZhangJiaFan':1,'bySiJiaoBSJiao':0,'cbOptVoice':0,'cbOfflineTime':0,
    'byPlayerCount':4,'byGamePlayerCount':4,'byPiaoFen':255}


@dataclass(frozen=True)
class NetRulesConfig(ProfitRulesConfig):
    profile:str=NET_PROFILE
    scoring:str=NET_SCORING
    max_multiplier:int=32
    haidi_bonus:bool=True
    call_transfer:bool=True
    kaixin_bonus:bool=True
    clear_multiplier:int=16
    transfer_mode:str='per_winner'

    def __post_init__(self):
        # Validate inherited controls without admitting this new packet into
        # old experiment factories or changing any historical fingerprint.
        values=asdict(self)
        for k in ('kaixin_bonus','clear_multiplier','transfer_mode'):values.pop(k)
        values.update(profile=OBSERVED_FRIEND_CLEAR16_PROFILE,scoring='observed-friend-subset-v1')
        ProfitRulesConfig(**values)
        if self.profile!=NET_PROFILE or self.scoring!=NET_SCORING:raise ValueError('unsupported net-value contract')
        if type(self.kaixin_bonus) is not bool or type(self.clear_multiplier) is not int or self.clear_multiplier not in (8,16):raise ValueError('explicit net scoring scenario required')
        if self.transfer_mode not in ('per_winner','split_total'):raise ValueError('explicit call-transfer allocation required')


class NetBloodBattleEnv(BloodBattleEnv):
    def __init__(self,seed=0,rules=None,dealer=None):
        rules=NetRulesConfig(**rules) if isinstance(rules,dict) else rules or NetRulesConfig()
        if not isinstance(rules,NetRulesConfig):raise ValueError('net environment requires its versioned rules')
        super().__init__(seed,rules,dealer)

    def _observed_friend(self):return True

    def _peng_response_allowed(self,p,t):
        return p not in self.winners and self.dingque[p]!=t//9 and self.hands[p].count(t)>=2

    def _known_room_options(self):
        return dict(NATIVE_OPTIONS,**super()._known_room_options(),byKaXinWu=int(self.rules.kaixin_bonus),
                    byHuJiaoZhuanYi=int(self.rules.call_transfer))

    def observe(self,seat=None):
        result=super().observe(seat)
        result['room']='178644' if self.rules.clear_multiplier==16 else 'experimental-clear8'
        return result

    def score_hand(self,p,extra=None,zimo=False,context=None):
        h=self.hands[p]+([] if extra is None else [extra]);ctx=dict(context or {})
        if extra is not None:ctx['winning_tile']=extra
        result=calc_fan(h,len(self.melds[p]),zimo=zimo,context=ctx,
            open_melds=self.melds[p],declared_meld_kinds=self.meld_kinds[p],
            room_options=self._known_room_options(),clear_duidui_multiplier=self.rules.clear_multiplier)
        # Independent experimental bonus toggles cannot be represented by the
        # combined native switch. Remove disabled terms explicitly.
        for enabled,name in ((self.rules.menqing_bonus,'门清'),(self.rules.zhongzhang_bonus,'中张')):
            if name in result['types'] and not enabled:
                result['fan']//=EXTRA_FAN[name];result['types'].remove(name)
        # Ensure independently enabled bonus remains supported even if the
        # combined room option was omitted by the inherited option builder.
        result['name']='+'.join(result['types']) or '平胡'
        return result

    def _win_context(self,zimo):
        ctx=super()._win_context(zimo)
        if zimo and self.drawn and self.last_draw_player==self.current_player and self.last_draw_tile is not None:
            ctx['winning_tile']=self.last_draw_tile
        elif not zimo and self.pending is not None:ctx['winning_tile']=self.pending['tile']
        return ctx

    def _after_hu(self):
        if not self.ron_winners:return super()._after_hu()
        source=self.pending['source'];t=self.pending['tile'];kind=self.pending['kind']
        if kind=='rob':self.hands[source].remove(t);self.discards[source].append(t)
        if self.rules.call_transfer and self.last_kong and kind=='discard':
            if self.last_kong['player']!=source:raise ValueError('call-transfer source does not match preceding kong')
            total=sum(e['amount'] for e in self.last_kong['payments'])
            winners=list(self.ron_winners)
            if self.rules.transfer_mode=='per_winner':amounts=[total]*len(winners)
            else:
                # Explicit clockwise ordering resolves indivisible integer
                # units; this scenario is a sensitivity hypothesis only.
                winners.sort(key=lambda p:(p-source)%4)
                q,r=divmod(total,len(winners));amounts=[q+int(i<r) for i in range(len(winners))]
            for p,a in zip(winners,amounts):
                if a:self._pay(source,p,a,'call_transfer')
        self._draw(self._next(source))

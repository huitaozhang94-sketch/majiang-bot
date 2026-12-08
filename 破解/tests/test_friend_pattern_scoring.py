from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'engine'), str(ROOT/'srv')]
from engine import mj_engine as E
from live_advice.friend_pattern_scoring import install_live, install_training
import decision_value as V
from training import net_environment
from training.evening_room_environment import EveningRoomEnvironment


@pytest.fixture
def scoring(monkeypatch):
    monkeypatch.setattr(V, '_winning_value', V._winning_value)
    monkeypatch.setattr(net_environment, 'calc_fan', net_environment.calc_fan)
    install_live(V)
    install_training()
    return EveningRoomEnvironment(19)


@pytest.mark.parametrize('digits,groups,win,changes,pattern,factor', [
    ('111222万88899933筒', [], '3筒', {}, '对对胡', 8),
    ('12378911万123789筒', [], '1万', {}, '全幺九', 16),
    ('12378911万123789筒', [], '1万', {'byYaoJiuJiangDui':0}, '平胡', 2),
    ('12378955万123789筒', [], '5万', {}, '平胡', 2),
    ('22255588万222555筒', [], '8万', {}, '将对', 32),
    ('22255588万222555筒', [], '8万', {'byYaoJiuJiangDui':0}, '对对胡', 16),
    ('123456789万22233筒', [], '3筒', {}, '一条龙', 8),
    ('123456789万22233筒', [], '3筒', {'byYiTiaoLong':0}, '平胡', 2),
    ('123456789万45633万', [], '3万', {'byYiTiaoLong':0}, '清一色', 8),
    ('234456万23467855筒', [], '5万', {}, '夹心五', 8),
    ('234456万23467855筒', [], '5筒', {}, '中张', 4),
    ('11223399万445566筒', [], '9万', {}, '七对', 8),
    ('11119999万111199筒', [], '9筒', {}, '龙七对', 16),
    ('55万', ['111万', '222万', '777筒', '888筒'], '5万', {}, '金钩钓', 8),
    ('55万', ['111万', '222万', '777筒', '888筒'], '5万', {'byJinGouDiao':0}, '对对胡', 4),
])
def test_public_value_and_training_payout_share_rules(scoring, digits, groups, win, changes, pattern, factor, monkeypatch):
    env = scoring
    cards, melds, tile = E.parse_hand(digits), [E.parse_hand(g) for g in groups], E.parse_hand(win)[0]
    opts = dict(env._known_room_options(), **changes)
    monkeypatch.setattr(env, '_known_room_options', lambda:opts)
    state = dict(my_index=0, room_options=opts, melds=[
        dict(type='peng', tiles=[V.tile(t) for t in group]) for group in melds])
    current = V._winning_value(cards, len(melds), state, winning_tile=tile)
    env.hands[0] = cards.copy()
    env.melds[0] = melds
    env.meld_kinds[0] = ['peng'] * len(melds)
    ctx = {'winning_tile':tile}
    trained = env.score_hand(0, context=ctx)
    assert current['name'] == trained['name']
    assert pattern in trained['types']
    assert current['fan'] == trained['fan'] == factor
    assert env._value(0, zimo=False, context=ctx) == min(32, factor)
    assert env._value(0, zimo=True, context=ctx) == min(32, factor*2)


def test_switching_between_native_rooms_does_not_reuse_wrong_score(scoring):
    cards = E.parse_hand('123456789万22233筒')
    scores = []
    for enabled in (1, 0, 0, 1):
        state = dict(my_index=0, melds=[], room_options=dict(scoring._known_room_options(), byYiTiaoLong=enabled))
        scores.append(V._winning_value(cards, 0, state, winning_tile=11)['fan'])
    assert scores == [8, 2, 2, 8]


@pytest.mark.parametrize('previous,expected', [([], 96), ([1], 64), ([1,3], 32)])
def test_capped_self_draw_is_paid_only_by_seats_still_playing(scoring, previous, expected):
    env = scoring
    env.current_player = 0
    env.winners = list(previous)
    env.hands[0] = E.parse_hand('22255588万222555筒')  # closed all-triplets of 2,5,8
    env._win(0)
    assert env.scores[0] == expected
    assert all(env.scores[s] == 0 for s in previous)
    assert sum(env.scores) == 0


@pytest.mark.parametrize('digits,exposed,win,expected,types', [
    ('444555666万22233筒', [], '5万', 16, {'对对胡','门清','中张'}),
    ('456万23467855筒', ['222万'], '5万', 4, {'平胡','夹心五','中张'}),
    ('456万23467855筒', ['222万'], '5筒', 2, {'平胡','中张'}),
    ('456万23467855筒', ['111万'], '5万', 2, {'平胡','夹心五'}),
    ('99911万123789筒', ['111筒'], '1万', 16, {'全幺九','根'}),
    ('11122233344455万', [], '5万', 32, {'清对','门清'}),
])
def test_exact_room_never_combines_bonuses_from_incompatible_splits(
        scoring, digits, exposed, win, expected, types, monkeypatch):
    from live_advice.evening_room_scoring import make_adapter
    room_rules = make_adapter(getattr(V.RR, 'legacy', V.RR))
    monkeypatch.setattr(V, 'RR', room_rules)
    env = scoring
    hand = E.parse_hand(digits)
    groups = [E.parse_hand(group) for group in exposed]
    code = E.parse_hand(win)[0]
    state = room_rules.bind(dict(room='511135', state=dict(
        my_index=0, room_options=env._known_room_options(),
        melds=[dict(type='peng', from_who=2, tiles=[V.tile(t) for t in g]) for g in groups])))['state']
    env.hands[0] = hand
    env.melds[0] = groups
    env.meld_kinds[0] = ['peng'] * len(groups)
    live = V._winning_value(hand, len(groups), state, winning_tile=code)
    train = env.score_hand(0, context={'winning_tile':code})
    assert live['fan'] == train['fan'] == expected
    assert set(live['name'].split('+')) == set(train['types']) == types

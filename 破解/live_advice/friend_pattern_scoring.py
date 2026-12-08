"""Select room-specific pattern tables while retaining the released decomposition scorer."""
from functools import lru_cache, wraps
import importlib.util


def _switches(options):
    return tuple(options.get(k, 1) != 0 for k in ('byYiTiaoLong', 'byYaoJiuJiangDui', 'byJinGouDiao'))


@lru_cache(maxsize=7)
def _engine_for(source, switches):
    # The released scorer has module-level pattern tables. Each non-default
    # combination owns its tables permanently, also for simultaneous rooms.
    spec = importlib.util.spec_from_file_location('_room_pattern_engine', source)
    scoring = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scoring)
    straight, terminals, gold_hook = switches
    if not straight:
        scoring.FAN_PATTERN['一条龙'] = 0
    if not terminals:
        scoring.YAO_JIU = frozenset()
        scoring.JIANG_PAI = frozenset()
    if not gold_hook:
        scoring._is_jingou_diao = lambda hand, meld_k: False
    return scoring


@lru_cache(maxsize=7)
def _live_for(value_source, engine_source, switches, rules):
    # Keep the existing per-hand cache and native meld / winning-tile
    # normalization. Each option combination needs a separate cache since
    # the frozen cache key predates these three switches.
    spec = importlib.util.spec_from_file_location('_room_pattern_value', value_source)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    value.E = _engine_for(engine_source, switches)
    value.RR = rules
    return value._winning_value


def install_live(value):
    original = value._winning_value
    if getattr(original, 'friend_pattern_switches', False):
        return

    @wraps(original)
    def winning_value(hand, meld_k, state, *args, **kwargs):
        switches = _switches(state.get('room_options') or {})
        score = original if all(switches) else _live_for(value.__file__, value.E.__file__, switches, value.RR)
        return score(hand, meld_k, state, *args, **kwargs)

    winning_value.friend_pattern_switches = True
    value._winning_value = winning_value


def install_training():
    from engine import mj_engine
    from training import net_environment
    original = net_environment.calc_fan
    if getattr(original, 'friend_pattern_switches', False):
        return

    @wraps(original)
    def score(hand, *args, **kwargs):
        switches = _switches(kwargs.get('room_options') or {})
        engine = mj_engine if all(switches) else _engine_for(mj_engine.__file__, switches)
        return engine.calc_fan(hand, *args, **kwargs)

    score.friend_pattern_switches = True
    net_environment.calc_fan = score

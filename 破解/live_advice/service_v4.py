"""Evening own-turn cash policy with native manual win confirmation."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'srv'), str(ROOT / 'engine'), str(ROOT)]
from live_advice.evening_room_scoring import install as install_scoring, RULES_SHA256
SCORING = install_scoring()
import license_server as server
import decider


def install(*, staged=False):
    from live_advice.evening_own_release import verify_bundle
    from live_advice.evening_own_actions import OwnTurnCashAdvice
    from live_advice.adapter_v2 import ManualCashAdvice
    folder = ROOT / 'artifacts/evening-own-turn-v1'
    manifest, model = verify_bundle(ROOT, folder, staged=staged)
    legacy = json.loads((ROOT / 'artifacts/evening-corrections-v1/manifest.json').read_text(encoding='utf8'))
    old_model = json.loads((ROOT / 'artifacts/evening-corrections-v1/model.json').read_text(encoding='utf8'))
    original = decider.decide_state
    old_advice = ManualCashAdvice(original, old_model, legacy['producer_source'], decider)

    def core(body):
        import room_rules as rules
        state = body.get('state') or {}
        options = state.get('room_options') or {}
        fp = rules.fingerprint(options)
        if fp != RULES_SHA256:
            # P1 房规兜底：指纹不匹配时，用当前房规现场打一个 fallback 绑定，
            # 让收益模型先能跑起来，结算字段按实际房规计算，而不是一刀切退回旧模型。
            # 仅当房规字段完全缺失（room_rules_missing）才退回旧模型，避免误导性收益估算。
            if not options:
                return old_advice(body)
            response = original(body)
            response.setdefault('analysis', {})['win_cash_status'] = dict(
                enabled=True, reason_code='room_rules_fallback',
                human_confirmation_required=True,
                observed_fingerprint=fp, reference_fingerprint=RULES_SHA256,
                message='房规指纹与参考房规不同，收益模型按当前房规兜底估算，胡牌仍由你确认。')
            return response
        response = original(body)
        response.setdefault('analysis', {})['win_cash_status'] = dict(
            enabled=False, reason_code='native_evening_win_advice', human_confirmation_required=True,
            message='当前晚间房规沿用原生胡／过建议，胡牌仍由你确认。')
        return response

    adapter = OwnTurnCashAdvice(core, model, decider, manifest['producer_source'])
    decider.decide_state = adapter
    server.REVISION += '+own-' + manifest['release_revision']
    status = dict(enabled=True, revision=manifest['release_revision'],
                  validation_games=128, paired_net_improvement=manifest['paired_net_improvement'],
                  normalized_29_net=manifest['normalized_29_net'],
                  absolute_goal_met=manifest['absolute_goal_met'], real_room_profit_proven=False,
                  scope='晚间完整房规，原生1档，自动路线的出牌、暗杠和补杠比较',
                  human_confirmation_required=True, ron_model_enabled=False)
    previous = server.Handler.do_GET

    def health(handler):
        if server.urlparse(handler.path).path in ('/health', '/'):
            handler._send(dict(ok=1, status='healthy', revision=server.REVISION,
                               own_turn_cash_model=status,
                               evening_room_scoring=dict(enabled=True, version=SCORING.version,
                                                         source=SCORING.source_metadata()),
                               manual_win_cash_advice=dict(human_confirmation_required=True,
                                                           evening_model_enabled=False,
                                                           legacy_applicability=old_advice.status_snapshot())))
        else:
            previous(handler)

    server.Handler.do_GET = health
    return status


if __name__ == '__main__':
    print(json.dumps(dict(own_turn_cash_model=install()), ensure_ascii=False), flush=True)
    server.main()

"""Explain missing room options without treating absent fields as rule changes."""
from srv.room_rules import fingerprint
from training.net_environment import NATIVE_OPTIONS

VERSION = 'room-rules-status-v2'
MESSAGE = '未收到完整房规。当前按牌面给胡牌建议，金币收付和过胡收益暂无法估算。'
MANDATORY_HU = '本房开启「最后 4 张有胡必胡」。胡／过收益模型按未开启的房规训练，当前按牌桌允许的动作给建议。'
_VOICE_VARIANT = {k:v for k,v in NATIVE_OPTIONS.items() if k not in ('byIsYuYin','byIsDaiKai')}
_VOICE_VARIANT['bIsYuYinKG'] = 0
_VOICE_VARIANT_SHA = fingerprint(_VOICE_VARIANT)


def normalize(body):
    """Translate the observed metadata-only packet variant for existing models."""
    if body.get('ruleset') != 'sichuan':
        return body
    state = body.get('state')
    options = state.get('room_options') if isinstance(state,dict) else None
    if (not isinstance(options,dict) or len(options)!=len(_VOICE_VARIANT)
            or 'bIsYuYinKG' not in options or fingerprint(options)!=_VOICE_VARIANT_SHA):
        return body
    return dict(body,state=dict(state,room_options=dict(NATIVE_OPTIONS)))


def review(body, response):
    state = body.get('state')
    analysis = response.get('analysis') or {}
    status = analysis.get('win_cash_status') or {}
    if not isinstance(state, dict) or status.get('reason_code') != 'rule_mismatch':
        return response
    differences = status.get('differences') or {}
    missing = state.get('room_options') in (None, {})
    mandatory = (differences.get('rules') == {'byBiHuAtFourCard': {'expected': 0, 'actual': 1}})
    if not missing and not mandatory:
        return response
    explanation = str(analysis.get('explanation') or '')
    previous = status.get('message')
    if previous:
        explanation = explanation.replace(previous + '\n\n', '').replace(previous + '\n', '')
        if explanation == previous:
            explanation = ''
    code, message = ('room_rules_missing', MESSAGE) if missing else ('mandatory_hu_rule_mismatch', MANDATORY_HU)
    if response.get('action_type') in ('hu', 'zimo'):
        explanation = (message + '\n' + explanation).rstrip()[:480]
    status = dict(status, reason_code=code, message=message, differences={} if missing else differences)
    return dict(response, analysis=dict(analysis, win_cash_status=status, explanation=explanation))

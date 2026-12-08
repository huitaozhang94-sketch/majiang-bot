"""Optional, certified learned discard ranking; explicit fallback status."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
MODEL_DIR=ROOT/'artifacts'/'rl'

def resolve(body):
    status={'requested':body.get('use_rl') is True,'used':False,'state':'off'}
    context={'status':status,'model':None}
    if not status['requested']:return context
    try:
        from training.registry import load_active
        from license_server import REVISION
        context['model']=load_active(MODEL_DIR,body,expected_revision=REVISION)
        status.update(state='ready',model_id=context['model']['fingerprint'],
                      message='RL模型已加载；本次仍须通过合法动作约束。')
    except (OSError,ValueError,TypeError,KeyError,ImportError) as exc:
        status.update(state='fallback',reason=type(exc).__name__,
            message='RL：暂无通过验证且匹配本房间的模型，使用规则策略。')
    return context

def choose(context,body,candidates,baseline,details=None):
    if not context or context.get('model') is None:return baseline
    try:
        from training.policy import choose_action,residual_distribution
        details=details or {}
        stats=context.get('_stats')
        if details.get('protect'):
            if stats is not None:stats['protected']=stats.get('protected',0)+1
            context['status'].update(used=False,state='ready',
                message='RL：保留当前牌型路线或防守出法，本次不调整。')
            return baseline
        actions=[{'type':'discard','tile':c} for c in sorted(set(candidates))]
        if context['model'].get('policy_kind')=='rule_residual_v1':
            vectors,probs=residual_distribution(context['model'],body,actions,baseline,details)
            rng=context.get('_training_rng')
            selected=(rng.choices(range(len(actions)),weights=probs)[0] if rng is not None
                      else max(range(len(actions)),key=lambda i:probs[i]))
            result=actions[selected]
            if rng is not None and len(actions)>1:
                context['_trajectory'].append((vectors,selected,probs))
        else:
            result=choose_action(body,actions,context['model'],deterministic=True)
        if result not in actions:raise ValueError('model returned illegal action')
        if stats is not None:
            stats['ranked']=stats.get('ranked',0)+1
            stats['changed']=stats.get('changed',0)+int(result['tile']!=baseline)
        context['status'].update(used=True,state='active',
            message='RL：已由训练模型比较合法出牌；模型固定，本局不在线改权重。')
        return result['tile']
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError) as exc:
        context['status'].update(state='fallback',reason=type(exc).__name__,
                                 message='RL：本次模型输入不兼容，已回退规则策略。')
        return baseline

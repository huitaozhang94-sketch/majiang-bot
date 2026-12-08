"""Staged incumbent-relative adapter; no startup hook or game-window input."""
from collections import OrderedDict
import copy
import threading

from .evening_own_actions import OwnTurnCashAdvice


class IncumbentOwnTurnCashAdvice(OwnTurnCashAdvice):
    """Retain established menu, consent and scope guards for a cash improvement."""

    def __init__(self,core,model,decider,producer_source,fitting_source):
        from training import evening_action_features as features,evening_action_model as ridge
        from training import incumbent_cash_improvement as learner
        from training.recorded_native_profile import CONTROLS
        incumbent,_=learner.validate(model)
        provenance=model.get('training_provenance',{})
        if (not isinstance(producer_source,str) or not producer_source
                or not isinstance(fitting_source,str) or not fitting_source
                or provenance.get('collector_source_sha256')!=producer_source
                or provenance.get('source_sha256')!=fitting_source
                or provenance.get('all_terminal_branches_replayed') is not True
                or provenance.get('old_native_continuation_labels_reused') is not False
                or model.get('fitting_mode')!='formal'):
            raise ValueError('Complete formal incumbent collector and fitting provenance required')
        self.core,self.decider=core,decider
        self.features,self.learner,self.ridge=features,learner,ridge
        self.model,self.incumbent,self.controls=copy.deepcopy(model),copy.deepcopy(incumbent),copy.deepcopy(CONTROLS)
        self.lock=threading.RLock();self.pending=OrderedDict()
        old_source=incumbent.get('training_provenance',{}).get('collector_source_sha256')
        if not isinstance(old_source,str) or not old_source:raise ValueError('Validated incumbent producer required')
        self.fallback=OwnTurnCashAdvice(core,incumbent,decider,old_source)

    def rank(self,observation,legal,baseline):
        vectors=[self.features.features(observation,action) for action in legal]
        native_index=legal.index(baseline)
        old_scores=self.ridge.predict_pool(self.incumbent,vectors,baseline_index=native_index)
        best=max(range(len(legal)),key=old_scores.__getitem__)
        anchor=best if old_scores[best]>1e-10 else native_index
        scores=self.learner.predict_pool(self.model,vectors,baseline_index=anchor)
        chosen=self.learner.selected_index(scores,anchor)
        return copy.deepcopy(legal[chosen]),scores

    def __call__(self,body):
        original=self.core(body)
        try:
            result=self.enrich(body,original)
        except (ValueError,TypeError,KeyError):
            result=copy.deepcopy(self.fallback(body))
            analysis=result.setdefault('analysis',{})
            analysis['incumbent_improvement_status']=dict(status='fallback_incumbent',
                message='新策略暂不可用，沿用已安装策略。')
            analysis['explanation']='新策略暂不可用，沿用已安装策略。\n'+str(analysis.get('explanation') or '')
            return result
        info=(result.get('analysis') or {}).get('own_turn_cash_status')
        if not isinstance(info,dict) or info.get('status')!='active':return result
        result=copy.deepcopy(result);analysis=result['analysis'];info=analysis['own_turn_cash_status']
        info.update(cash_score_anchor='frozen_installed_incumbent',
            reference_model_sha256=self.model['reference_model_sha256'])
        explanation=str(analysis.get('explanation') or '').replace('相对原生候选','相对已安装策略候选')
        if '相对已安装策略候选' not in explanation:
            scores,legal,chosen=info.get('relative_cash_scores'),info.get('legal_actions'),info.get('selected_action')
            if isinstance(scores,list) and isinstance(legal,list) and chosen in legal:
                explanation=(f'相对已安装策略候选的完整终局模拟净分差估计 {scores[legal.index(chosen)]:+.2f}。\n'
                    +explanation)
        analysis['explanation']=explanation
        return result

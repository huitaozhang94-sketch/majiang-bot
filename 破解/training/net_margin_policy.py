"""Training-selected cash margin, never a Hu/fire business constraint."""
from collections import defaultdict
import math
import numpy as np
from . import net_cash_policy as BASE
from .net_research_selector import NetResearchSelector
M=BASE.M
MARGINS=(0.,1.,2.,4.)
goal_met=BASE.goal_met


def choose(cash,*,baseline_index,minimum_gain):
    if type(minimum_gain) not in (int,float) or not math.isfinite(minimum_gain) or minimum_gain<0:raise ValueError('finite nonnegative cash margin required')
    selected=BASE.choose(cash,baseline_index=baseline_index)
    return selected if cash[selected]>max(1e-10,minimum_gain) else baseline_index


def evaluate(rows,model,*,minimum_gain):
    x,target,w,groups=M.arrays(rows);pred=x@M.matrix(model).T;by_hand=defaultdict(list)
    for (hand,root),idx in groups.items():
        base=next(i for i in idx if rows[i]['baseline']);chosen=idx[choose(pred[idx,0],baseline_index=idx.index(base),minimum_gain=minimum_gain)]
        by_hand[hand].append([target[chosen,0],int(chosen!=base),max(target[idx,0])-target[chosen,0],target[chosen,1],target[chosen,2]])
    metrics={key:float(np.average(value,weights=w)) for j,name in enumerate(('cash','hu','fire'))
        for key,value in [(name+'_pair_mse',(pred[:,j]-target[:,j])**2),(name+'_zero_mse',target[:,j]**2)]}
    return metrics,{h:np.mean(v,axis=0).tolist() for h,v in by_hand.items()}


class MarginNetResearchSelector(NetResearchSelector):
    def select(self,obs,legal,baseline,*,controls,manual_plan):
        margin=self.model.get('minimum_predicted_gain') if isinstance(self.model,dict) else None
        if self.enabled and (type(margin) not in (int,float) or margin not in MARGINS):
            fallback=NetResearchSelector(self.model,expected_source=self.expected_source,enabled=False,simulate_manual_choices=self.simulate_manual_choices)
            return dict(fallback.select(obs,legal,baseline,controls=controls,manual_plan=manual_plan),status='unsupported_cash_margin')
        r=super().select(obs,legal,baseline,controls=controls,manual_plan=manual_plan)
        if r['status']!='offline_net_cash_choice' or r['advice_action']==baseline:return r
        if max(r['signed_predictions'][0])<=max(1e-10,margin):
            return dict(r,action=None if r['requires_manual_confirmation'] and not self.simulate_manual_choices else baseline,
                advice_action=baseline,status='net_margin_retains_native')
        return r

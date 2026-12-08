"""Condition terminal cash on public pressure or sequence inventory evidence."""
import copy
from . import confirmed_ron_budget as BASE

KIND='confirmed-combined-ron-context-cash-v1'
PASSED_RULE=BASE.PASSED_RULE
RESPONSE_SEMANTICS=BASE.RESPONSE_SEMANTICS
public_budget=BASE.public_budget


def group(budget,config):
    ratio=BASE.group(budget,config['granularity'],False)
    context=config['context_feature']
    if context=='peer_pressure':bit=budget['maximum_peer_threat_feature']>=.3
    elif context=='sequence_support':bit=budget['sequence_companion_support_feature']>=.25
    else:raise ValueError('known public context required')
    return ratio+':'+context+':'+str(int(bit))


def recommend(observation,legal,base,model,**kwargs):
    # Reuse the tested manual-consent and source/profile guards. Project the
    # learned context's cash estimate onto the guard's ordinary ratio key;
    # neither the observation nor any executable action is modified.
    if model.get('kind')!=KIND:
        return BASE.recommend(observation,legal,base,{},**kwargs)
    try:
        budget=public_budget(observation);value=model['values'].get(group(budget,model),0.)
        compatible=copy.deepcopy(model);compatible['kind']=BASE.KIND;compatible['capacity_split']=False
        compatible['values']={BASE.group(budget,model['granularity'],False):value}
        result=BASE.recommend(observation,legal,base,compatible,**kwargs)
        if result['applicable']:result['context_group']=group(budget,model)
        return result
    except (ValueError,KeyError,TypeError):
        return BASE.recommend(observation,legal,base,{},**kwargs)

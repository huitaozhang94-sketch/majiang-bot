"""Opt-in profit actor with a linear net-score head and two binary heads.

Reuse the existing public candidate encoder, normalized actor and Adam. Every
legal win has positive pass support. No production loader accepts this schema.
"""
import copy
import math
import numpy as np
from . import full_policy as F, candidate_policy as D
from .rules import ProfitRulesConfig

VERSION='experimental-public-profit-win-choice-ac-v2'
HEADS=['net_score_div_32','whole_round_hu','whole_round_dealin']
EXTRAS=['accept_income']
STATE_EXTRAS=['offer_income','per_payer','payers','passed_value','pass_lock','none_rule','until_draw_rule','higher_only_rule']
ACTION_DIM=D.ACTION_DIM+len(EXTRAS)
STATE_DIM=F.STATE_DIM+len(STATE_EXTRAS)
SCORE_SCALE=32.
fingerprint=F.fingerprint
save_model=F.save_model
public_analysis=D.public_analysis


def validate_constraints(state):
    if not isinstance(state,dict) or state.get('target_hu_rate')!=.8 or state.get('target_dealin_rate')!=.3:
        raise ValueError('profit targets must remain hu .80 / dealin .30')
    for k in ('hu_weight','dealin_weight'):
        v=state.get(k)
        if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=100:raise ValueError('invalid dual weight')
    if type(state.get('updates')) is not int or state['updates']<0:raise ValueError('invalid dual updates')


def new_model(rules,seed=1729,hidden=32,scope='win_choice'):
    if not isinstance(rules,ProfitRulesConfig):raise ValueError('explicit profit experimental rules required')
    if scope not in ('win_choice','all'):raise ValueError('invalid learning scope')
    model=D.new_model(rules.fingerprint(),seed,hidden,normalize_actor=True)
    model.update(schema=VERSION,rules=rules.to_dict(),value_heads=HEADS.copy(),profit_features=EXTRAS.copy(),
                 profit_state_features=STATE_EXTRAS.copy(),
                 scope=scope,score_scale=SCORE_SCALE,win_accept_prior=.65)
    model['params']['actor_action']=np.vstack([model['params']['actor_action'],np.zeros((len(EXTRAS),hidden))])
    rng=np.random.default_rng(seed+7919)
    for name in ('actor_state','value_state'):
        model['params'][name]=np.vstack([model['params'][name],rng.normal(0,1/math.sqrt(STATE_DIM),(len(STATE_EXTRAS),hidden))])
    model['params']['value_out']=np.zeros((hidden,3));model['params']['value_intercept']=np.zeros(3)
    model['constraints']={'target_hu_rate':.8,'target_dealin_rate':.3,'hu_weight':1.,'dealin_weight':1.,'updates':0}
    model['training']={'episodes':0,'train_seeds':[],
        'seed_partitions':{'train':[60000,1000000],'validation':[2000000,3000000],'test':[3000000,4000000]},
        'objective':'mean_unclipped_net_score/32 + dual_hu - dual_dealin',
        'algorithm':'frozen_batch_profit_three_head_actor_critic',
        'scope':'experimental_simulation_no_production_activation'}
    return model


def load_model(path,rules_fingerprint=None):
    import json
    from pathlib import Path
    p=Path(path)
    if p.stat().st_size>32_000_000:raise ValueError('model too large')
    raw=json.loads(p.read_text(encoding='utf8'))
    rules=ProfitRulesConfig(**raw.get('rules',{}));fp=rules.fingerprint()
    if rules_fingerprint is not None and fp!=rules_fingerprint:raise ValueError('rules fingerprint mismatch')
    m=F.load_model(path,fp,expected_schema=VERSION,value_heads=3,action_dim=ACTION_DIM,state_dim=STATE_DIM)
    if (m.get('value_heads')!=HEADS or m.get('profit_features')!=EXTRAS or m.get('profit_state_features')!=STATE_EXTRAS
            or m.get('candidate_features')!=D.EXTRA_FEATURES
            or m.get('actor_core')!='rms_centered_v1' or m.get('score_scale')!=32.
            or m.get('scope') not in ('win_choice','all') or m.get('win_accept_prior')!=.65):
        raise ValueError('invalid profit model contract')
    validate_constraints(m.get('constraints'))
    if m['training'].get('seed_partitions')!=new_model(rules)['training']['seed_partitions']:
        raise ValueError('invalid seed partitions')
    return m


def encode_state(observation):
    s=observation.get('state',observation);offer=s.get('win_offer') or {}
    total=float(offer.get('total_income',0));per=float(offer.get('payment_per_payer',0))
    threshold=s.get('passed_win_value');mode=s.get('passed_win_rule','none')
    # Shared context belongs in state. Putting these values in every action
    # column would cancel them under the normalized actor's action centering.
    values=[math.tanh(total/32),
            math.tanh(per/32),float(offer.get('payers',0))/3,
            math.tanh(float(threshold or 0)/32),float(threshold is not None),
            float(mode=='none'),float(mode=='until_draw'),float(mode=='higher_until_draw')]
    return F._finite(np.concatenate([F.encode_state(observation),values]),STATE_DIM)


def encode_action(observation,action,teacher):
    s=observation.get('state',observation);offer=s.get('win_offer') or {}
    values=[math.tanh(float(offer.get('total_income',0))/32)*int(action['type'] in ('hu','zimo'))]
    return F._finite(np.concatenate([D.encode_action(observation,action,teacher),values]),ACTION_DIM)


def _forward(model,x,a,teacher,allowed,prior):
    probs,_,h,hv=F._forward(model,x,a,teacher,allowed,prior)
    z=hv@model['params']['value_out']+model['params']['value_intercept']
    values=z.copy();e=np.exp(-np.abs(z[1:]))
    values[1:]=np.where(z[1:]>=0,1/(1+e),e/(1+e))
    return probs,values,h,hv


def distribution(model,observation,actions,teacher_index):
    validate_constraints(model['constraints'])
    if not actions or type(teacher_index) is not int or not 0<=teacher_index<len(actions):raise ValueError('invalid choices')
    x=encode_state(observation);a=np.stack([encode_action(observation,v,i==teacher_index) for i,v in enumerate(actions)])
    wins=np.array([v['type'] in ('hu','zimo') for v in actions]);allowed=np.ones(len(actions),dtype=bool)
    prior=D.fixed_prior(model,observation,actions,a[:,:D.ACTION_DIM],teacher_index)
    if wins.any():
        # Acceptance is the conservative initial action, with substantial support
        # for declining. Zimo decline is a legal discard/kong, never fake guo.
        nwin=int(wins.sum());other=len(actions)-nwin
        if other:prior=np.where(wins,math.log(model['win_accept_prior']/nwin),math.log((1-model['win_accept_prior'])/other))
    elif model['scope']=='win_choice':
        allowed[:]=False;allowed[teacher_index]=True
    p,v,_,_=_forward(model,x,a,teacher_index,allowed,prior)
    return p,v,{'state':x,'actions':a,'teacher':teacher_index,'allowed':allowed,'prior':prior,
        'probs':p.copy(),'value':v.copy(),'has_win_offer':bool(wins.any()),
        'constraint_weights':(model['constraints']['hu_weight'],model['constraints']['dealin_weight'])}


def choose(model,observation,actions,teacher_index,rng,training=False):
    p,_,r=distribution(model,observation,actions,teacher_index)
    index=rng.choices(range(len(actions)),weights=p)[0] if training else int(p.argmax())
    r['chosen']=index
    return index,r


def gradients(model,episodes):
    validate_constraints(model['constraints'])
    if not episodes or not sum(len(t) for t,_,_,_ in episodes):raise ValueError('empty profit batch')
    p=model['params'];g={k:np.zeros_like(v) for k,v in p.items()};steps=sum(len(t) for t,_,_,_ in episodes)
    weights=(model['constraints']['hu_weight'],model['constraints']['dealin_weight'])
    for trajectory,net,hu,dealin in episodes:
        if not math.isfinite(net) or hu not in (0,1) or dealin not in (0,1):raise ValueError('invalid outcomes')
        target=np.array([net/SCORE_SCALE,hu,dealin],dtype=float)
        for r in trajectory:
            if r.get('constraint_weights')!=weights:raise ValueError('batch duals changed')
            x,a=r['state'],r['actions'];probs,v,h,hv=_forward(model,x,a,r['teacher'],r['allowed'],r['prior'])
            if not np.allclose(probs,r['probs'],rtol=1e-9,atol=1e-12) or not np.allclose(v,r['value'],rtol=1e-9,atol=1e-12):
                raise ValueError('off-policy profit batch')
            residual=target-r['value'];adv=residual[0]+weights[0]*residual[1]-weights[1]*residual[2]
            dl=probs.copy();dl[r['chosen']]-=1;dl*=adv/len(episodes)
            g['actor_out']+=h.T@dl
            dh=dl[:,None]*p['actor_out']*(1-h*h);dcontext=dh.sum(axis=0)
            raw=x@p['actor_state']+p['actor_bias'];inv=1/np.sqrt(np.mean(raw*raw)+1e-5)
            dc=dcontext*inv-raw*np.mean(dcontext*raw)*inv**3
            g['actor_state']+=np.outer(x,dc);g['actor_bias']+=dc
            g['actor_action']+=a.T@(dh-dh.mean(axis=0))
            # Linear squared net regression; independent BCE event targets.
            dv=(v-target)/steps
            g['value_out']+=np.outer(hv,dv);g['value_intercept']+=dv
            d=(1-hv*hv)*(p['value_out']@dv)
            g['value_state']+=np.outer(x,d);g['value_bias']+=d
    return g


def update(model,episodes,learning_rate=.01):
    return F.apply_gradients(model,gradients(model,episodes),learning_rate,optimizer='adam')


def update_constraints(state,games,learning_rate=.1):
    validate_constraints(state)
    if not games or not math.isfinite(learning_rate) or not 0<learning_rate<=10:raise ValueError('invalid dual batch')
    wins=deals=0;net=[];seeds=set()
    for game in games:
        seat=game.get('candidate_seat');seed=game.get('seed')
        if game.get('terminal') is not True or type(seat) is not int or not 0<=seat<4 or type(seed) is not int or seed in seeds:
            raise ValueError('invalid complete game identity')
        seeds.add(seed)
        for key in ('hu','dealin'):
            if len(game.get(key,[]))!=4 or any(type(x) is not int or x<0 for x in game[key]):raise ValueError('invalid outcomes')
        score=game.get('scores',[])
        if len(score)!=4 or any(not math.isfinite(x) for x in score) or abs(sum(score))>1e-9:raise ValueError('invalid score ledger')
        wins+=game['hu'][seat]>0;deals+=game['dealin'][seat]>0;net.append(score[seat])
    hu=wins/len(games);dealin=deals/len(games)
    next_state={**state,'hu_weight':max(0.,min(100.,state['hu_weight']+learning_rate*(.8-hu))),
        'dealin_weight':max(0.,min(100.,state['dealin_weight']+learning_rate*(dealin-.3))),'updates':state['updates']+1}
    return next_state,{'scope':'training_batch_only','games':len(games),'target_hu_rate':.8,'target_dealin_rate':.3,
        'hu_rate':hu,'dealin_rate':dealin,'mean_net_score':sum(net)/len(net),'point_targets_met':hu>=.8 and dealin<=.3}

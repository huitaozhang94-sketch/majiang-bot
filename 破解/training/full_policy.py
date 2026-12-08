"""Offline whole-action public-state actor/critic; JSON artifacts, no live hook."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import numpy as np
from .policy import _tiles, _shape, tile_code

VERSION='public-whole-action-ac-v1'
KINDS=('discard','dingque','huanpai','peng','gang','hu','zimo','guo')
STAGES=('huanpai','dingque','discard','hu_response','meld_response','terminal')
KONGS=('peng','ming','an','bu')
STATE_DIM=54+4*(27+27+108+4+1+1+4)+6+27+5+2+8
ACTION_DIM=8+27+4+4+27+3+1


def _one(index,size):
    x=[0.]*size
    if index is not None:x[index]=1.
    return x


def _seat(values,seat,default):
    if isinstance(values,list):return values[seat] if seat<len(values) else default
    return (values or {}).get(str(seat),(values or {}).get(seat,default))


def _hist(tiles):
    c=Counter(_tiles(tiles))
    return [min(4,c[t])/4 for t in range(27)]


def _finite(vector,size):
    x=np.asarray(vector,dtype=np.float64)
    if x.shape!=(size,) or not np.isfinite(x).all():raise ValueError('invalid public feature vector')
    return x


def encode_state(observation):
    """Only named public fields are read; seats are relative to the actor."""
    s=observation.get('state',observation);own=s.get('my_index',0)
    x=_hist(s.get('hand',[]))+_hist(s.get('river',[]))
    won=s.get('won_players',[])
    for relative in range(4):
        p=(own+relative)%4
        melds=s.get('melds',[]) if relative==0 else _seat(s.get('opponent_melds'),p,[])
        kinds=s.get('meld_kinds',[]) if relative==0 else _seat(s.get('opponent_meld_kinds'),p,[])
        history=list(_tiles(_seat(s.get('discards'),p,[])))
        x+=_hist(melds)+_hist(history)
        # Fixed chronological slots, with zero padding at the start.
        for t in [None]*max(0,4-len(history))+history[-4:]:x+=_one(t,27)
        lack=_seat(s.get('dingque_suits'),p,None)
        if p==own and lack is None:lack=s.get('dingque_suit',s.get('dingque'))
        x+=_one(lack if lack in (0,1,2) else 3,4)
        score=_seat(s.get('scores'),p,0)
        x+=[float(p in won),math.tanh(float(score)/64)]+[kinds.count(k)/4 for k in KONGS]
    stage=s.get('stage')
    x+=_one(STAGES.index(stage) if stage in STAGES else None,len(STAGES))
    pending=s.get('current_tile',s.get('pending_tile'))
    x+=_one(tile_code(pending) if pending is not None else None,27)
    source=s.get('pending_source',s.get('last_discard_player'))
    x+=_one((source-own)%4 if type(source) is int else 4,5)
    remaining=s.get('remaining_tiles')
    if type(remaining) not in (int,float) or not math.isfinite(remaining):raise ValueError('unknown wall count')
    x+=[max(0.,min(1.,remaining/55)),float(bool(s.get('is_my_turn')))]
    available=observation.get('available',[])
    x+=[float(k in available) for k in KINDS]
    return _finite(x,STATE_DIM)


def encode_action(observation,action):
    s=observation.get('state',observation);kind=action.get('type')
    if kind not in KINDS:raise ValueError('unsupported action kind')
    hand=list(_tiles(s.get('hand',[])));after=hand[:];mk=len(s.get('melds') or [])
    affected=list(_tiles(action.get('tiles',[]))) if kind=='huanpai' else ([tile_code(action['tile'])] if 'tile' in action else [])
    if kind=='discard':remove=affected
    elif kind=='huanpai':remove=affected
    elif kind=='peng':remove=affected*2;mk+=1
    elif kind=='gang':
        kong=action.get('kind')
        if kong not in ('ming','an','bu'):raise ValueError('unknown kong kind')
        remove=affected*({'ming':3,'an':4,'bu':1}[kong]);mk+=int(kong!='bu')
    else:remove=[]
    for t in remove:
        if t not in after:raise ValueError('action removes absent tile')
        after.remove(t)
    lack=action.get('suit') if kind=='dingque' else s.get('dingque_suit',s.get('dingque'))
    xt,pairs,connected,_=_shape(tuple(sorted(after)),mk)
    x=_one(KINDS.index(kind),len(KINDS))+_hist(affected)
    x+=_one(lack if lack in (0,1,2) else 3,4)
    kong=action.get('kind') if kind=='gang' else ('peng' if kind=='peng' else None)
    x+=_one(KONGS.index(kong) if kong in KONGS else None,4)+_hist(after)
    x+=[-xt/8,pairs/7,min(1.,connected/60),sum(t//9==lack for t in after)/14]
    return _finite(x,ACTION_DIM)


def _shapes(hidden,value_heads=1,action_dim=ACTION_DIM,state_dim=STATE_DIM):
    return {'actor_state':(state_dim,hidden),'actor_action':(action_dim,hidden),
        'actor_bias':(hidden,),'actor_out':(hidden,),
        'value_state':(state_dim,hidden),'value_bias':(hidden,),
        'value_out':(hidden,) if value_heads==1 else (hidden,value_heads),
        'value_intercept':(value_heads,)}


def new_model(rules_fingerprint,seed=1729,hidden=32):
    if type(hidden) is not int or not 4<=hidden<=128:raise ValueError('invalid hidden size')
    rng=np.random.default_rng(seed);params={k:np.zeros(shape) for k,shape in _shapes(hidden).items()}
    for k in ('actor_state','actor_action','value_state'):
        params[k]=rng.normal(0,1/math.sqrt(params[k].shape[0]),params[k].shape)
    return {'schema':VERSION,'rules_fingerprint':rules_fingerprint,'hidden':hidden,
        'exploration':.08,'params':params,'training':{'episodes':0,'train_seeds':[]}}


def _forward(model,x,actions,teacher,allowed,prior=None):
    p=model['params'];n=len(actions)
    if not n or type(teacher) is not int or not 0<=teacher<n:raise ValueError('invalid teacher index')
    action_projection=actions@p['actor_action']
    if model.get('actor_core')=='rms_centered_v1':
        raw=x@p['actor_state']+p['actor_bias']
        context=raw/np.sqrt(np.mean(raw*raw)+1e-5)
        h=np.tanh(context+action_projection-action_projection.mean(axis=0))
    else:h=np.tanh(x@p['actor_state']+action_projection+p['actor_bias'])
    hv=np.tanh(x@p['value_state']+p['value_bias'])
    logits=h@p['actor_out']
    if prior is not None:
        if prior.shape!=(n,) or not np.isfinite(prior).all():raise ValueError('invalid fixed action prior')
        logits+=prior
    elif n>1:
        eps=model['exploration']
        logits-=math.log((n-1)*(1-eps)/eps);logits[teacher]+=math.log((n-1)*(1-eps)/eps)
    logits=np.where(allowed,logits,-np.inf)
    e=np.exp(logits-np.max(logits));probs=e/e.sum()
    if p['value_out'].ndim==1:
        value=float(hv@p['value_out']+p['value_intercept'][0])
    else:
        z=hv@p['value_out']+p['value_intercept'];e=np.exp(-np.abs(z))
        value=np.where(z>=0,1/(1+e),e/(1+e))
    return probs,value,h,hv


def distribution(model,observation,legal_actions,teacher_index):
    if not legal_actions:raise ValueError('no legal actions')
    x=encode_state(observation);a=np.stack([encode_action(observation,v) for v in legal_actions])
    wins=np.array([v['type'] in ('hu','zimo') for v in legal_actions])
    allowed=wins if wins.any() else np.ones(len(a),dtype=bool)
    probs,value,_,_=_forward(model,x,a,teacher_index,allowed)
    return probs,value,{'state':x,'actions':a,'teacher':teacher_index,'allowed':allowed,
        'probs':probs.copy(),'value':value}


def choose(model,observation,actions,teacher_index,rng,training=False):
    probs,_,record=distribution(model,observation,actions,teacher_index)
    index=rng.choices(range(len(actions)),weights=probs)[0] if training else int(probs.argmax())
    record['chosen']=index
    return index,record


def gradients(model,episodes):
    if model['params']['value_out'].ndim!=1:raise ValueError('use constrained gradients for event heads')
    if not episodes or any(not math.isfinite(r) for _,r in episodes):raise ValueError('invalid episodes')
    p=model['params'];g={k:np.zeros_like(v) for k,v in p.items()};steps=sum(len(t) for t,_ in episodes)
    if not steps:return g
    for trajectory,reward in episodes:
        for r in trajectory:
            x,a=r['state'],r['actions'];probs,value,h,hv=_forward(model,x,a,r['teacher'],r['allowed'])
            if not np.allclose(probs,r['probs'],rtol=1e-9,atol=1e-12):raise ValueError('off-policy batch')
            advantage=reward-r['value']
            dl=probs.copy();dl[r['chosen']]-=1;dl*=advantage/len(episodes)
            g['actor_out']+=h.T@dl
            dh=dl[:,None]*p['actor_out']*(1-h*h)
            g['actor_state']+=np.outer(x,dh.sum(axis=0))
            g['actor_action']+=a.T@dh;g['actor_bias']+=dh.sum(axis=0)
            dv=.5*(value-reward)/steps
            g['value_out']+=hv*dv;g['value_intercept'][0]+=dv
            d=(1-hv*hv)*p['value_out']*dv
            g['value_state']+=np.outer(x,d);g['value_bias']+=d
    return g


def update(model,episodes,learning_rate=.01,optimizer='sgd'):
    return apply_gradients(model,gradients(model,episodes),learning_rate,optimizer)


def apply_gradients(model,g,learning_rate=.01,optimizer='sgd'):
    if not math.isfinite(learning_rate) or learning_rate<=0:raise ValueError('invalid learning rate')
    if optimizer not in ('sgd','adam') or model.get('optimizer_kind',optimizer)!=optimizer:
        raise ValueError('incompatible optimizer')
    if (set(g)!=set(model['params']) or any(v.shape!=model['params'][k].shape or not np.isfinite(v).all() for k,v in g.items())):
        raise ValueError('invalid gradients')
    norm=math.sqrt(sum(float((v*v).sum()) for v in g.values()))
    if not math.isfinite(norm):raise ValueError('nonfinite gradient norm')
    scale=min(1.,5/max(norm,1e-12))
    model['optimizer_kind']=optimizer
    if optimizer=='adam':
        state=model.setdefault('optimizer_state',{'step':0,
            'm':{k:np.zeros_like(v) for k,v in g.items()},'v':{k:np.zeros_like(v) for k,v in g.items()}})
        state['step']+=1;t=state['step']
        for k,v in g.items():
            grad=scale*v
            state['m'][k]=.9*state['m'][k]+.1*grad
            state['v'][k]=.999*state['v'][k]+.001*grad*grad
            model['params'][k]-=learning_rate*(state['m'][k]/(1-.9**t))/(np.sqrt(state['v'][k]/(1-.999**t))+1e-8)
    else:
        for k,v in g.items():model['params'][k]-=learning_rate*scale*v
    if any(not np.isfinite(v).all() for v in model['params'].values()):raise ValueError('nonfinite model update')
    return norm


def _packet(model):
    def plain(value):
        if isinstance(value,np.ndarray):return value.tolist()
        if isinstance(value,dict):return {k:plain(v) for k,v in value.items()}
        if isinstance(value,list):return [plain(v) for v in value]
        return value
    return plain(model)


def fingerprint(model):
    body=_packet(model);body.pop('fingerprint',None)
    return hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def save_model(model,path):
    packet=_packet(model);packet['fingerprint']=fingerprint(model)
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(packet,allow_nan=False),encoding='utf8');temp.replace(path)


def load_model(path,rules_fingerprint,*,expected_schema=VERSION,value_heads=1,action_dim=ACTION_DIM,state_dim=STATE_DIM):
    path=Path(path)
    if path.stat().st_size>32_000_000:raise ValueError('model too large')
    model=json.loads(path.read_text(encoding='utf8'));hidden=model.get('hidden')
    if expected_schema==VERSION and model.get('actor_core') not in (None,'plain'):
        raise ValueError('actor core incompatible with scalar schema')
    if (model.get('schema')!=expected_schema or value_heads not in (1,2,3) or model.get('rules_fingerprint')!=rules_fingerprint
            or type(hidden) is not int or not 4<=hidden<=128):raise ValueError('incompatible whole-action model')
    if type(action_dim) is not int or not ACTION_DIM<=action_dim<=256:raise ValueError('invalid action feature size')
    if type(state_dim) is not int or not STATE_DIM<=state_dim<=STATE_DIM+64:raise ValueError('invalid state feature size')
    shapes=_shapes(hidden,value_heads,action_dim,state_dim)
    if set(model.get('params',{}))!=set(shapes):raise ValueError('invalid model parameters')
    model['params']={k:np.asarray(v,dtype=np.float64) for k,v in model['params'].items()}
    if any(v.shape!=shapes[k] or not np.isfinite(v).all() for k,v in model['params'].items()):raise ValueError('invalid model tensor')
    if model.get('optimizer_kind') not in (None,'sgd','adam'):raise ValueError('unknown optimizer')
    if model.get('optimizer_kind')=='adam':
        opt=model.get('optimizer_state',{})
        if type(opt.get('step')) is not int or opt['step']<1:raise ValueError('invalid optimizer step')
        for moment in ('m','v'):
            if set(opt.get(moment,{}))!=set(shapes):raise ValueError('invalid optimizer moments')
            opt[moment]={k:np.asarray(v,dtype=np.float64) for k,v in opt[moment].items()}
            if any(v.shape!=shapes[k] or not np.isfinite(v).all() or (moment=='v' and (v<0).any()) for k,v in opt[moment].items()):
                raise ValueError('invalid optimizer tensor')
    if type(model.get('exploration')) not in (int,float) or not 0<model['exploration']<1:raise ValueError('invalid exploration')
    metadata=model.get('training',{})
    if (type(metadata.get('episodes')) is not int or metadata['episodes']<0
            or not isinstance(metadata.get('train_seeds'),list)
            or any(type(s) is not int for s in metadata['train_seeds'])):raise ValueError('invalid training metadata')
    if model.get('fingerprint')!=fingerprint(model):raise ValueError('model fingerprint mismatch')
    return model

"""Experimental compact public-offer Q for one first-offer deviation from pi.

Quote provenance must be established by the caller/strict label loader. Native
room quotes and production activation are not supplied by this module. Ordinary
ron support requires source-history tail plus physical-river evidence: simulator
river lists are seat-concatenated, not globally chronological. These necessary
checks do not claim to recognize every rob-kong/synchronization situation.
"""
from collections import Counter
import copy
import hashlib
import json
import math
from pathlib import Path
import sys
import numpy as np
from . import semantic_win_q as Sem
from .rules import ProfitRulesConfig

VERSION='experimental-actual-public-offer-win-q-v1'
ACTIONS=['accept','decline']
SCALE=32.
FEATURES=['offer_income','per_payer','payers','is_zimo','has_drawn','remaining',
    'own_draw_horizon','active_opponents','potential_shanten','potential_outs',
    'potential_wait_kinds','potential_wait_value','potential_max_fan','pair_units',
    'suit_concentration','own_melds','own_kongs','opponent_max_melds','opponent_heuristic_threat',
    'opportunity_visible_copies','opportunity_tile_known','passed_value','passed_value_present',
    'mode_none','mode_until_draw','mode_higher_until_draw','own_discard_history','wait_lack_support']
STATE_DIM=len(FEATURES)
SELECTION_RULE='net_after_root_div32 + hu_after_root - dealin_after_root; ties accept'
FIXED_CONFIG={'hidden':8,'epochs':200,'learning_rate':.01,'seed':1729}
fingerprint=Sem.F.fingerprint


def _dependencies():
    srv=str(Path(__file__).resolve().parents[1]/'srv')
    if srv not in sys.path:sys.path.insert(0,srv)
    from srv import decider as D
    import infer as I
    return D,D.V,D.E,I,D.S,D.V.visible_counts


def source_fingerprint():
    # Sem binds S/C/P/F/runner/rules plus the complete baseline srv/engine tree.
    h=hashlib.sha256(Sem.source_fingerprint().encode())
    for name,path in [('actual_win_q.py',Path(__file__)),
                      ('profit_policy.py',Path(Sem.P.__file__)),
                      ('full_policy.py',Path(Sem.F.__file__)),
                      ('rules.py',Path(__file__).with_name('rules.py'))]:
        h.update(name.encode());h.update(path.read_bytes())
    D,V,E,I,SV,_=_dependencies()
    for module in (D,V,E,I,SV):
        path=Path(module.__file__);h.update(path.name.encode());h.update(path.read_bytes())
    h.update(Path(D.V.visible_counts.__code__.co_filename).read_bytes())
    return h.hexdigest()


def _number(value,name,minimum=0.):
    if type(value) not in (int,float) or not math.isfinite(value) or value<minimum:
        raise ValueError('invalid public '+name)
    return float(value)


def _seat(values,seat,default=None):
    return Sem.C._seat(values,seat,default)


def _tile(value):
    D=_dependencies()[0]
    code=D.V.tile_code(value)
    if code is None:raise ValueError('invalid public tile')
    return {'suit':code//9,'rank':code%9+1}


def _tiles(values):
    if not isinstance(values,list):raise ValueError('public tile list required')
    return [_tile(value) for value in values]


def _melds(values):
    if not isinstance(values,list) or len(values)>4:raise ValueError('invalid public melds')
    out=[]
    for original in values:
        if not isinstance(original,dict):raise ValueError('native public meld provenance required')
        cards=_tiles(original.get('tiles'));codes=[t['suit']*9+t['rank']-1 for t in cards]
        if len(cards) not in (3,4) or len(set(codes))!=1:raise ValueError('unsupported public blood-battle meld')
        m={k:copy.deepcopy(original[k]) for k in ('type','kind','gang_kind','from_who','concealed') if k in original}
        m['tiles']=cards
        kind=m.get('gang_kind',m.get('kind',m.get('type')))
        if len(cards)==3:
            if kind not in ('peng',None) and m.get('type')!='peng':raise ValueError('inconsistent public peng')
            m['type']='peng'
        elif kind in ('an','an_gang','angang','暗杠'):
            # An explicit public kind is sufficient; never infer an from an
            # unqualified concealed flag or from unavailable private context.
            m['type']='an';m['kind']='an';m['gang_kind']='an'
        out.append(m)
    return out


def public_state(case,rules):
    """Read only current named public fields; no IDs, targets or future labels."""
    if not isinstance(rules,ProfitRulesConfig) or not isinstance(case,dict):
        raise ValueError('explicit experimental rules/public case required')
    raw=case.get('observation')
    if not isinstance(raw,dict):raise ValueError('public case observation required')
    own=raw.get('my_index')
    if type(own) is not int or own not in range(4):raise ValueError('invalid public own seat')
    phase=raw.get('is_my_turn');drawn=raw.get('has_drawn')
    if type(phase) is not bool or type(drawn) is not bool:raise ValueError('explicit draw/phase bool required')
    offer=raw.get('win_offer')
    if not isinstance(offer,dict) or offer.get('kind') not in ('hu','zimo'):
        raise ValueError('trusted current public win quote required')
    offer={k:copy.deepcopy(offer.get(k)) for k in ('kind','total_income','payment_per_payer','payers')}
    income=_number(offer['total_income'],'offer income');per=_number(offer['payment_per_payer'],'per-payer income')
    payers=offer['payers']
    if type(payers) is not int or not 1<=payers<=3 or income<=0 or per<=0 or not math.isclose(income,per*payers,rel_tol=1e-10,abs_tol=1e-10):
        raise ValueError('inconsistent public win quote')
    zimo=offer['kind']=='zimo'
    if phase!=zimo or (zimo and not drawn):raise ValueError('win quote draw/phase mismatch')
    available=case.get('available')
    if not isinstance(available,list) or offer['kind'] not in available:
        raise ValueError('quote is not in current public menu')
    if ('discard' if zimo else 'guo') not in available:raise ValueError('missing public decline menu')
    won=raw.get('won_players')
    if (not isinstance(won,list) or any(type(p) is not int or p not in range(4) for p in won)
            or len(set(won))!=len(won) or own in won):raise ValueError('invalid public winners')
    if payers!=(3-len(won) if zimo else 1):raise ValueError('public payer count mismatch')
    remain=raw.get('remaining_tiles')
    if type(remain) is not int or not 0<=remain<=108:raise ValueError('known public wall count required')
    lack=raw.get('dingque_suit',_seat(raw.get('dingque_suits'),own))
    if type(lack) is not int or lack not in (0,1,2):raise ValueError('confirmed public lack suit required')
    if 'passed_win_value' not in raw:raise ValueError('current public pass memory field required')
    passed=raw['passed_win_value']
    if passed is not None:_number(passed,'pass value')
    if raw.get('passed_win_rule',rules.passed_win)!=rules.passed_win:raise ValueError('pass rule mismatch')
    history={};opponents={};lacks={}
    for p in range(4):
        history[str(p)]=_tiles(_seat(raw.get('discards'),p))
        lp=_seat(raw.get('dingque_suits'),p)
        if type(lp) is not int or lp not in (0,1,2):raise ValueError('confirmed public lacks required')
        lacks[str(p)]=lp
        if p!=own:opponents[str(p)]=_melds(_seat(raw.get('opponent_melds'),p,[]))
    s={'hand':_tiles(raw.get('hand')),'melds':_melds(raw.get('melds')),'opponent_melds':opponents,
        'river':_tiles(raw.get('river')),'discards':history,'dingque_suit':lack,'dingque_suits':lacks,
        'won_players':list(won),'remaining_tiles':remain,'my_index':own,'is_my_turn':phase,
        'has_drawn':drawn,'win_offer':offer,'passed_win_value':passed,'passed_win_rule':rules.passed_win,
        'stage':'discard' if zimo else 'hu_response','scores':[0]*4}
    source=raw.get('pending_source',raw.get('last_discard_player'))
    pending=raw.get('pending_tile')
    if not zimo:
        if type(source) is not int or source not in range(4) or source==own or source in won:
            raise ValueError('ordinary ron public source required')
        pending=_tile(pending)
        if not history[str(source)] or history[str(source)][-1]!=pending or pending not in s['river']:
            raise ValueError('ordinary ron requires source-history tail and unclaimed physical river evidence')
        s.update(pending_source=source,last_discard_player=source,current_tile=pending,pending_tile=pending)
    else:
        s.update(pending_source=None,current_tile=None,pending_tile=None)
        if raw.get('drawn_tile') is not None:
            identity=_tile(raw['drawn_tile'])
            if identity not in s['hand']:raise ValueError('drawn tile identity conflicts with public hand')
            s['drawn_tile']=identity
    codes=lambda cards:[t['suit']*9+t['rank']-1 for t in cards]
    physical=Counter(codes(s['hand'])+codes(s['river']))
    for meld in s['melds']+[m for values in opponents.values() for m in values]:physical.update(codes(meld['tiles']))
    if any(n>4 for n in physical.values()):raise ValueError('inconsistent public physical inventory copies')
    D,V,E,_,_,_=_dependencies();hand=codes(s['hand']);mk=len(s['melds'])
    complete=hand if zimo else hand+codes([pending])
    if len(hand)+3*mk!=(14 if zimo else 13) or not E.is_hu(complete,mk) or not V.legal_suits(complete,s):
        raise ValueError('win quote conflicts with public complete hand/lack')
    return {'state':s,'available':list(available)}


def quoted_accept_income(case,rules):return float(public_state(case,rules)['state']['win_offer']['total_income'])


def features(case,rules):
    obs=public_state(case,rules);s=obs['state'];D,V,E,I,SV,visible_counts=_dependencies()
    own=s['my_index'];hand=D.hand_from_state(s);mk=len(s['melds']);visible=visible_counts(s,own)
    zimo=s['win_offer']['kind']=='zimo'
    if zimo:
        options=V.discard_options(hand,mk,s,visible)
        if not options:raise ValueError('no public legal discard potential')
        best=min(options,key=lambda o:(o['shanten'],-o['ukeire'],-o['wait_value'],o['tile']))
        potential=list(hand);potential.remove(best['tile'])
    else:potential=list(hand);best=V.summary(potential,mk,s,visible)
    waits=best['waits'];max_fan=max((value['fan'] for value in waits.values()),default=0.)
    all_cards=potential+[D.V.tile_code(t) for meld in s['melds'] for t in meld['tiles']]
    counts=Counter(potential);suit=Counter(t//9 for t in all_cards)
    profiles=I.infer_all(s,own)
    alive=[p for p in range(4) if p!=own and p not in s['won_players']]
    identity=s.get('drawn_tile') if zimo else s['pending_tile']
    code=V.tile_code(identity) if identity is not None else None
    known=code is not None;offer=s['win_offer'];passed=s['passed_win_value'];mode=rules.passed_win
    outs=sum(value['count'] for value in waits.values())
    support=(sum(value['count']*sum(s['dingque_suits'][str(p)]==tile//9 for p in alive)
                 for tile,value in waits.items())/(outs*len(alive))) if outs and alive else 0.
    t=math.tanh
    values=[t(offer['total_income']/32),t(offer['payment_per_payer']/32),offer['payers']/3,
        float(zimo),float(s['has_drawn']),min(1.,s['remaining_tiles']/55),
        SV.own_draw_horizon(s,own,cap=4)/4,len(alive)/3,
        max(0.,min(1.,best['shanten']/4)),t(best['ukeire']/16),len(waits)/27,
        t(best['wait_value']/64),t(max_fan/16),sum(n//2 for n in counts.values())/7,
        max(suit.values(),default=0)/max(1,len(all_cards)),mk/4,
        sum(len(m['tiles'])==4 for m in s['melds'])/4,
        max((len(s['opponent_melds'][str(p)]) for p in alive),default=0)/4,
        max((float(p['tenpai_prob']) for p in profiles.values()),default=0.),
        visible.get(code,0)/4 if known else 0.,float(known),t(float(passed or 0)/32),float(passed is not None),
        float(mode=='none'),float(mode=='until_draw'),float(mode=='higher_until_draw'),
        t(len(s['discards'][str(own)])/20),support]
    x=np.asarray(values,dtype=float)
    if x.shape!=(STATE_DIM,) or not np.isfinite(x).all():raise ValueError('invalid compact public feature vector')
    return x


def new_model(rules,hidden=8,seed=1729):
    if not isinstance(rules,ProfitRulesConfig) or hidden!=8 or seed!=1729:
        raise ValueError('fixed precommitted hidden8/seed1729 required')
    model=Sem.new_model(rules,hidden,seed)
    model['params']['W']=np.random.default_rng(seed).normal(0,1/math.sqrt(STATE_DIM+2),(STATE_DIM+2,hidden))
    model.update(schema=VERSION,actions=ACTIONS.copy(),state_dim=STATE_DIM,features=FEATURES.copy(),
        source_sha256=source_fingerprint(),selection_rule=SELECTION_RULE,actual_worlds_per_root=1,
        accept_events='analytic hu=1/dealin=0; no accepted event training loss',
        quote_anchor='current public win_offer.total_income/32 plus learned nonnegative extra',
        feature_scope='public best potential is a feature, not the fixed decline action; no tile IDs',
        scope='experimental hero first legal win offer only, then frozen public baseline pi; no production activation',
        fixed_configuration=FIXED_CONFIG.copy(),real_game_calibrated=False)
    return model


def _forward(model,x,actions,anchors):
    # Same RMS-before-tanh/Softplus kernel as Sem, with compact input width.
    x=np.asarray(x,dtype=float);a=np.asarray(actions);anchor=np.asarray(anchors,dtype=float)
    if (x.ndim!=2 or x.shape[1]!=STATE_DIM or len(x)<1 or a.shape!=(len(x),)
            or a.dtype.kind not in 'iu' or not np.isin(a,[0,1]).all()
            or anchor.shape!=(len(x),) or not np.isfinite(x).all()
            or not np.isfinite(anchor).all() or (anchor<0).any()):raise ValueError('invalid compact semantic Q input')
    inp=np.hstack([x,np.eye(2)[a]]);p=model['params'];raw=inp@p['W']+p['b']
    h=np.tanh(raw/np.sqrt(np.mean(raw*raw,axis=1,keepdims=True)+1e-5));z=h@p['V']+p['c']
    pred=z.copy();u=z[:,0]-5;accepted=a==0
    pred[accepted,0]=anchor[accepted]+np.maximum(u[accepted],0)+np.log1p(np.exp(-np.abs(u[accepted])))
    e=np.exp(-np.abs(z[:,1:]));pred[:,1:]=np.where(z[:,1:]>=0,1/(1+e),e/(1+e))
    return pred,inp,h,z


def raw_predict(model,x,actions,anchors):
    """Unanchored accept event outputs are auxiliary diagnostics only."""
    return _forward(model,x,actions,anchors)[0]


def predict(model,x,actions,anchors):
    pred=raw_predict(model,x,actions,anchors);accepted=np.asarray(actions)==0
    pred[accepted,1]=1.;pred[accepted,2]=0.
    return pred


def loss_gradients(model,x,actions,anchors,target):
    pred,inp,h,z=_forward(model,x,actions,anchors);target=np.asarray(target,dtype=float);n=len(pred)
    accepted=np.asarray(actions)==0;continued=~accepted
    if (target.shape!=pred.shape or not np.isfinite(target).all()
            or ((target[:,1:]<0)|(target[:,1:]>1)).any()
            or not np.array_equal(target[accepted,1:],np.tile([1.,0.],(accepted.sum(),1)))
            or (target[accepted,0]<np.asarray(anchors)[accepted]-1e-12).any()):raise ValueError('invalid anchored Q targets')
    event=np.maximum(z[:,1:],0)-z[:,1:]*target[:,1:]+np.log1p(np.exp(-np.abs(z[:,1:])))
    loss=float((.5*((pred[:,0]-target[:,0])**2).sum()+event[continued].sum())/n)
    dz=pred-target;dz[accepted,1:]=0.
    u=z[accepted,0]-5;e=np.exp(-np.abs(u));dz[accepted,0]*=np.where(u>=0,1/(1+e),e/(1+e));dz/=n
    dh=(dz@model['params']['V'].T)*(1-h*h)
    raw=inp@model['params']['W']+model['params']['b'];inv=1/np.sqrt(np.mean(raw*raw,axis=1,keepdims=True)+1e-5)
    draw=dh*inv-raw*np.mean(dh*raw,axis=1,keepdims=True)*inv**3
    return loss,{'V':h.T@dz,'c':dz.sum(axis=0),'W':inp.T@draw,'b':draw.sum(axis=0)}


def select(predictions):
    pred=np.asarray(predictions,dtype=float)
    if (pred.shape!=(2,3) or not np.isfinite(pred).all() or not np.array_equal(pred[0,1:],[1.,0.])
            or ((pred[:,1:]<0)|(pred[:,1:]>1)).any()):raise ValueError('anchored two-action estimates required')
    utility=pred[:,0]+pred[:,1]-pred[:,2]
    return int(utility[1]>utility[0])


def choose(model,case,rules):
    """Conditional experiment only; caller tracks hero's first offer locally."""
    if rules.fingerprint()!=model['rules_fingerprint']:raise ValueError('rules mismatch')
    x=features(case,rules);anchor=quoted_accept_income(case,rules)/SCALE
    pred=predict(model,np.stack([x,x]),np.array([0,1]),np.array([anchor,anchor]))
    return {'semantic_action':ACTIONS[select(pred)],'predictions':pred,
        'selection_rule':SELECTION_RULE,'real_game_calibrated':False,
        'scope':'first offer only; subsequent opportunities use baseline; experimental estimates'}


def _validate_model(model):
    rules=ProfitRulesConfig(**model.get('rules',{}))
    if (model.get('schema')!=VERSION or model.get('hidden')!=8 or model.get('state_dim')!=STATE_DIM
            or model.get('features')!=FEATURES or model.get('actions')!=ACTIONS
            or model.get('score_scale')!=SCALE or model.get('hidden_core')!='rms_before_tanh_v1'
            or model.get('rules_fingerprint')!=rules.fingerprint() or model.get('selection_rule')!=SELECTION_RULE
            or type(model.get('actual_worlds_per_root')) is not int or model.get('actual_worlds_per_root')!=1
            or model.get('fixed_configuration')!=FIXED_CONFIG or model.get('real_game_calibrated') is not False):
        raise ValueError('incompatible actual public-offer Q schema/contract')
    if model.get('source_sha256')!=source_fingerprint():raise ValueError('actual Q source fingerprint mismatch')
    shapes={'W':(STATE_DIM+2,8),'b':(8,),'V':(8,3),'c':(3,)}
    if set(model.get('params',{}))!=set(shapes):raise ValueError('invalid Q parameters')
    if any(np.asarray(v).shape!=shapes[k] or not np.isfinite(v).all() for k,v in model['params'].items()):
        raise ValueError('invalid Q tensors')
    return rules


def save_model(model,path):
    _validate_model(model);Sem.F.save_model(model,path)


def load_model(path,expected_rules_fingerprint=None,expected_label_contract=None):
    path=Path(path)
    if path.stat().st_size>32_000_000:raise ValueError('model too large')
    def pairs(items):
        out={}
        for key,value in items:
            if key in out:raise ValueError('duplicate model JSON key')
            out[key]=value
        return out
    model=json.loads(path.read_text(encoding='utf8'),object_pairs_hook=pairs)
    if not isinstance(model,dict):raise ValueError('model object required')
    try:model['params']={k:np.asarray(v,dtype=float) for k,v in model['params'].items()}
    except (KeyError,TypeError,ValueError) as exc:raise ValueError('invalid Q parameters') from exc
    _validate_model(model)
    if fingerprint(model)!=model.get('fingerprint'):raise ValueError('actual Q fingerprint mismatch')
    if expected_rules_fingerprint is not None and model['rules_fingerprint']!=expected_rules_fingerprint:
        raise ValueError('rules fingerprint mismatch')
    if expected_label_contract is not None and model['training'].get('label_contract')!=expected_label_contract:
        raise ValueError('label contract mismatch')
    return model


def train(data,epochs=200,learning_rate=.01,hidden=8,seed=1729,output=None):
    """Consume already strictly loaded actual-one-world labels; no file loader."""
    if {'hidden':hidden,'epochs':epochs,'learning_rate':learning_rate,'seed':seed}!=FIXED_CONFIG:
        raise ValueError('fixed precommitted 8/200/.01/1729 configuration required')
    if data.get('actual_worlds_per_root')!=1 or data.get('public_EV_certified') is not False:
        raise ValueError('actual one-world experimental data required')
    rules=ProfitRulesConfig(**data['rules']);contract=data.get('contract')
    if not isinstance(contract,list) or len(contract)!=3 or contract[:2]!=[Sem.S.source_fingerprint(),rules.fingerprint()]:
        raise ValueError('actual label source/rules contract mismatch')
    roots=[];groups={}
    for root in data['roots']:
        case=root['case'];group=case['hand_id'];split=root['split']
        if split not in ('train','validation') or (group in groups and groups[group]!=split):
            raise ValueError('source game group crosses train/validation split')
        groups[group]=split
        if split!='train':continue
        if (root.get('worlds')!=1 or root.get('actions')!=ACTIONS or root.get('baseline_index')!=0
                or case['source'].get('first_legal_win_offer_index')!=1):raise ValueError('first-offer actual label scope required')
        target=np.asarray(root['target'],dtype=float);world=np.asarray(root['world_targets'],dtype=float)
        anchor=quoted_accept_income(case,rules)/SCALE
        if (target.shape!=(2,3) or world.shape!=(1,2,3) or not np.array_equal(world[0],target)
                or not np.isfinite(target).all() or not np.isin(target[:,1:],[0,1]).all()
                or not np.array_equal(target[0,1:],[1,0]) or target[0,0]<anchor-1e-12):
            raise ValueError('invalid actual future labels/accept anchor')
        roots.append((root,features(case,rules),anchor,target,group))
    if not roots:raise ValueError('no supported training roots')
    model=new_model(rules,hidden,seed);x=np.stack([v[1] for v in roots for _ in ACTIONS]);actions=np.tile([0,1],len(roots))
    anchors=np.array([v[2] for v in roots for _ in ACTIONS]);target=np.vstack([v[3] for v in roots])
    losses=[];before={k:v.copy() for k,v in model['params'].items()}
    for _ in range(epochs):
        loss,gradient=loss_gradients(model,x,actions,anchors,target)
        Sem.F.apply_gradients(model,gradient,learning_rate,optimizer='adam');losses.append(loss)
    model['training'].update(epochs=epochs,learning_rate=learning_rate,train_groups=sorted({v[4] for v in roots}),
        public_roots=len(roots),actual_worlds_per_root=1,root_equal_weighted=True,
        source_sha256=source_fingerprint(),label_contract=copy.deepcopy(contract),
        manifest_sha256=data['manifest_sha256'],manifest_lineage=copy.deepcopy(data.get('manifest_lineage',[])),
        execution_fingerprints=copy.deepcopy(data.get('execution_fingerprints',[])),
        initial_loss=losses[0],final_loss=losses[-1],
        parameter_change_norm=math.sqrt(sum(float(((v-before[k])**2).sum()) for k,v in model['params'].items())))
    if output:save_model(model,output)
    return model

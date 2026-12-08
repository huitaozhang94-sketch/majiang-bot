import copy
import importlib.util
from pathlib import Path

import pytest


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result)
    return result


def test_import_repair_validates_real_terminal_packets_and_rejects_changed_cash():
    directory=Path('diagnostics/20261118-incumbent-ranking')
    original=module('probe_original_reproduction',directory/'probe_variance.py')
    repaired=module('probe_import_repaired',directory/'probe_variance_v2.py')
    from test_full_action_targets import physical_root
    from training.offline_feature_cache import offline_feature_cache
    C=repaired.collector();state=C.runtime();driver=state['driver']
    env=physical_root([4,4,4,4,0,2,6,8,9,10,12,14,16,17])
    root_id='regression-known-root';index=0;sample=repaired.world(env,root_id,index)
    root=dict(root_id=root_id,pool=sample.legal_actions())
    with state['acceleration'](),offline_feature_cache():
        results=[C.implementation().branch(sample,a,lambda public,legal:legal[0]) for a in root['pool']]
    source=dict(source_sha256='f'*64)
    packet=dict(source_sha256=source['source_sha256'],root_id=root_id,wall_index=index,
        wall_seed=repaired.wall_seed(root_id,index),world_id=state['root_digest'](sample),results=results)
    packet['payload_sha256']=driver.digest(packet)
    with pytest.raises(NameError,match='json'):
        original.validate_packet(packet,sample,root,index,source,state,C)
    repaired.validate_packet(packet,sample,root,index,source,state,C)
    changed=copy.deepcopy(packet);changed['results'][0]['future_net']+=1
    changed['payload_sha256']=driver.digest({k:v for k,v in changed.items() if k!='payload_sha256'})
    with pytest.raises(ValueError,match='ledger replay'):
        repaired.validate_packet(changed,sample,root,index,source,state,C)


def test_import_repair_uses_exact_same_wall_schedule():
    directory=Path('diagnostics/20261118-incumbent-ranking')
    old=module('probe_old_seed',directory/'probe_variance.py')
    new=module('probe_new_seed',directory/'probe_variance_v2.py')
    for root_id in ('909000-8','909001-91'):
        assert [old.wall_seed(root_id,i) for i in range(32)]==[new.wall_seed(root_id,i) for i in range(32)]

from collections import Counter
import importlib.util
import json
from pathlib import Path
import pytest


def loader():
    path=Path(__file__).resolve().parents[1]/'diagnostics/20261117-event-policy/evaluate.py'
    spec=importlib.util.spec_from_file_location('event_evaluation_test',path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def test_event_evaluation_balances_every_role_and_keeps_absolute_goal():
    m=loader()
    for phase,n in [('control',16),('development',48),('heldout',128)]:
        rows=m.scheduled_games(phase)
        assert Counter((r['dealer'],r['relative_role']) for r in rows)==Counter({(d,r):n//16 for d in range(4) for r in range(4)})
    assert m.PROTOCOL['absolute_targets']=={'net_per29_gt':100,'hu_rate_min':.8,'dealin_rate_max':.3}


def test_global_final_reservation_and_deterministic_choice(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path);monkeypatch.setattr(m,'GLOBAL_LOCK',tmp_path/'global.json')
    for weight,gain in [(.25,1),(.5,2),(1.,0)]:
        rows=[]
        for item in m.scheduled_games('development'):
            a={'net_score':0,'hu':1,'dealin':0,'action_sha256':'old','initial_world_sha256':'fixed','scores':[0]*4}
            scores=[0]*4;scores[item['hero']]=gain;scores[(item['hero']+1)%4]=-gain
            b=dict(a,net_score=gain,action_sha256='new' if gain else 'old',scores=scores)
            rows.append(dict(item,baseline=a,candidate=b,delta=gain))
        r={'source':'source','phase':'development','weight':weight,'valid':True,'rows':rows,'summary':m.summary(rows)}
        (tmp_path/f'development-{weight}.json').write_text(json.dumps(r),encoding='utf8')
    chosen=m.choose_development('source');assert chosen['weight']==.5
    (tmp_path/'selection.json').write_text(json.dumps(chosen),encoding='utf8')
    assert m.claim_heldout('source')==chosen
    assert m.GLOBAL_LOCK.exists()
    with pytest.raises(ValueError):m.claim_heldout('source')


def test_any_existing_final_strength_blocks_new_choice(tmp_path,monkeypatch):
    m=loader();monkeypatch.setattr(m,'OUT',tmp_path);monkeypatch.setattr(m,'GLOBAL_LOCK',tmp_path/'global.json')
    (tmp_path/'heldout-0.25.checkpoint.json').write_text('[]',encoding='utf8')
    with pytest.raises(ValueError,match='heldout'):m.claim_heldout('source')


def test_event_registration_binds_real_selected_model_and_full_adapter_source(tmp_path,monkeypatch):
    import os
    m=loader();target=tmp_path/'registered'
    if os.name=='nt':target=Path('\\\\?\\'+str(target))
    monkeypatch.setattr(m,'OUT',target)
    model,source=m.register()
    manifest=json.loads((m.OUT/'source-manifest.json').read_text(encoding='utf8'))
    assert source==manifest['source'] and model['training_eligible'] is True
    assert {'training/event_selector.py','training/joint_event_boost.py','training/joint_selector.py',
        'diagnostics/20261117-independent-native-targets/evaluate_joint.py'}<=set(manifest['files'])

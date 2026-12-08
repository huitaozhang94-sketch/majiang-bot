import json
from pathlib import Path
from test_event_selector import wrapper


def test_progress_adapter_keeps_zero_and_manual_win_semantics():
    from training.progress_selector import ProgressResearchSelector
    base={'type':'discard','tile':4}
    assert ProgressResearchSelector({},enabled=True).select({},[],base)['action'] is base
    obs,legal,model=wrapper(True)
    result=ProgressResearchSelector(model,1.,enabled=True).select(obs,legal,legal[0],manual_plan={'mode':'auto'})
    assert result['action'] is None and result['legal_actions']==legal and result['requires_manual_confirmation']


def test_real_frozen_predictor_respects_progress_and_retains_wide_wait():
    from training.progress_selector import ProgressResearchSelector
    root=Path(__file__).resolve().parents[1];folder=root/'diagnostics/20261117-event-policy'
    model=json.loads((folder/'trial-v1/model.json').read_text(encoding='utf8'))
    selector=ProgressResearchSelector(model,1.,enabled=True,simulate_manual_choices=True)
    for seed,veto in [(772013,True),(772123,True),(772127,False)]:
        row=json.loads((folder/f'failed-policy-replays-v1/{seed}.json').read_text(encoding='utf8'))['changed_public_frames'][0]
        obs={'room':'178644','state':row['public_state'],'available':sorted({a['type'] for a in row['pool']})}
        result=selector.select(obs,row['pool'],row['baseline'],manual_plan={'mode':'auto'})
        assert result['action']==(row['baseline'] if veto else row['candidate'])
        assert result['progress_guard']['veto'] is veto

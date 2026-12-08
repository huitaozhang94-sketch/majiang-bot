import json
import numpy as np
import pytest
from training.rules import ProfitRulesConfig


def test_real_complete_game_produces_public_win_choices_and_zero_sum_ledger():
    from training import profit_runner as R, profit_policy as P
    m=P.new_model(ProfitRulesConfig(passed_win='until_draw'))
    game,records=R.play_game(60000,m,0,training=True,compare_wins=1)
    R.validate_game(game,records,60000,0,m,2000)
    assert game['terminal'] and sum(game['scores'])==0 and records
    assert len(records)==game['policy_stats']['compared']
    for r in records:
        assert not set(r)&{'env','wall','hands','rng_state','snapshot'}
    for row in game['win_comparisons']:
        assert row['accept']['terminal'] and row['decline']['terminal']
        assert row['decline_minus_accept']==row['decline']['net_score']-row['accept']['net_score']
        assert row['scope']=='simulator_hidden_state_paired_outcomes_not_public_ev'


def test_real_training_updates_parameters_and_reports_separate_objectives(tmp_path):
    from training import profit_runner as R, profit_policy as P
    m=R.train(episodes=2,seed_start=60000,workers=1,batch_size=2,output=tmp_path/'m.json')
    last=m['training']['last_run']
    assert last['accepted_games']==2 and last['errors']==[]
    assert last['parameter_change_norm']>0
    assert last['actor_parameter_change_norm']>=0 and last['critic_parameter_change_norm']>0
    assert last['win_policy_change']['states']==last['win_offers']
    assert all(k in last for k in ('mean_net_score','hu_rate','dealin_rate','win_offers','declined_wins'))
    loaded=P.load_model(tmp_path/'m.json')
    assert P.fingerprint(loaded)==P.fingerprint(m)
    assert len((tmp_path/'m.games.jsonl').read_text().splitlines())==2
    # Incomplete real simulator runs cannot commit gradients or duals.
    bad=R.train(episodes=1,seed_start=60010,workers=1,max_steps=1,output=tmp_path/'bad.json')
    assert bad['training']['episodes']==0 and bad['constraints']['updates']==0
    assert 'optimizer_state' not in bad and bad['training']['last_run']['errors']


def test_partitions_prevent_training_on_validation_or_test_even_without_overlap(tmp_path):
    from training import profit_runner as R, profit_policy as P
    with pytest.raises(ValueError,match='partition'):
        R.train(episodes=1,seed_start=2000000,workers=1,output=tmp_path/'bad.json')
    m=P.new_model(ProfitRulesConfig());m['training']['source_sha256']=R.source_fingerprint()
    P.save_model(m,tmp_path/'m.json')
    with pytest.raises(ValueError,match='partition'):
        R.evaluate(tmp_path/'m.json',pairs=1,seed_start=60000,workers=1,output=tmp_path/'bad.json')


def test_80_30_and_250_are_independent_of_each_other_and_tiny_samples_cannot_certify():
    from training import profit_runner as R
    pairs=[]
    for seed in range(4):
        games=[{'terminal':True,'seed':seed,'candidate_seat':p,'scores':[4,4,-4,-4],
                'hu':[1,1,0,0],'dealin':[0]*4} for p in (0,1)]
        pairs.append({'valid':True,'seed':seed,'games':games,'delta':2.})
    report=R.assess(pairs,aggregate_games=100,aggregate_target=250)
    assert report['point_event_targets_met']
    assert not report['conservative_event_targets_met']
    assert report['aggregate_score']['estimate']==400
    assert report['aggregate_score']['target']==250
    assert report['aggregate_score']['historical_counterfactual_verified'] is False
    assert report['real_game_verification'] is False
    assert R.assess(pairs)['aggregate_score']['estimate'] is None


def test_evaluation_actual_games_and_test_seeds_are_consumed_once(tmp_path,monkeypatch):
    from training import profit_runner as R, profit_policy as P
    monkeypatch.setattr(R,'EXPOSURE_REGISTRY',tmp_path/'shared-exposure.json',raising=False)
    m=P.new_model(ProfitRulesConfig());m['training']['source_sha256']=R.source_fingerprint()
    P.save_model(m,tmp_path/'m.json')
    out=R.evaluate(tmp_path/'m.json',pairs=1,seed_start=3000000,split='test',workers=1,
                   aggregate_games=20,output=tmp_path/'e.json',compare_wins=0)
    assert out['valid'] and out['candidate']['complete_games']==2
    assert out['assessment']['aggregate_score']['games']==20
    assert out['fresh_evaluation_seeds'] and out['split']=='test'
    # A copied checkpoint in another directory cannot make the same test fresh.
    second=tmp_path/'other-directory'/'m.json';P.save_model(m,second)
    with pytest.raises(ValueError,match='exposed'):
        R.evaluate(second,pairs=1,seed_start=3000000,split='test',workers=1,output=tmp_path/'e2.json')


def test_explicit_pretraining_transfer_preserves_lineage_and_seeds_resets_optimizer(tmp_path):
    from training import profit_runner as R,profit_policy as P
    m=P.new_model(ProfitRulesConfig(),scope='all')
    m['training'].update(source_sha256='a'*64,episodes=2,train_seeds=[60000],
                         real_case_curriculum={'accepted_continuations':200,'seeds':[71000]})
    env=__import__('training.environment',fromlist=['BloodBattleEnv']).BloodBattleEnv(3,rules=ProfitRulesConfig())
    actions=env.legal_actions();_,_,record=P.distribution(m,env.observe(),actions,0);record['chosen']=0
    P.update(m,[([record],1.,1,0)])
    old=tmp_path/'parent.json';P.save_model(m,old);parent_bytes=old.read_bytes();parent_fp=P.fingerprint(m)
    new=R.train(episodes=1,seed_start=61000,pretrained=old,max_steps=1,workers=1,output=tmp_path/'new.json')
    assert old.read_bytes()==parent_bytes
    assert new['training']['episodes']==0 and new['training']['train_seeds']==[60000,61000,71000]
    assert new['training']['real_case_curriculum']=={'accepted_continuations':200,'seeds':[71000]}
    lineage=new['training']['pretraining']
    assert lineage['model_fingerprint']==parent_fp and lineage['source_sha256']=='a'*64
    assert lineage['episodes']==2 and lineage['optimizer_reset'] is True
    assert new['training']['source_sha256']==R.source_fingerprint()
    assert 'optimizer_state' not in new and 'optimizer_kind' not in new
    for k,v in m['params'].items():np.testing.assert_array_equal(v,new['params'][k])
    with pytest.raises(ValueError,match='overlap'):
        R.train(episodes=1,seed_start=60000,pretrained=old,workers=1,output=tmp_path/'overlap.json')
    with pytest.raises(ValueError,match='overlap'):
        R.train(episodes=1,seed_start=71000,pretrained=old,workers=1,output=tmp_path/'root-overlap.json')
    with pytest.raises(ValueError,match='choose'):
        R.train(episodes=1,resume=old,pretrained=old,workers=1,output=tmp_path/'both.json')

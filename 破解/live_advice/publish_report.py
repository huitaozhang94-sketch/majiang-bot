"""Update the existing report data; preserve its historical 29 actual games."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'native_ui'))
from native_review_panel import build_review_views


if __name__=='__main__':
    out=ROOT/'artifacts/manual-ron-advice-v1';app=ROOT.parent/'解包/WeileMahjongBot'
    target=app/'review_status.json';before=target.read_bytes();sha=lambda b:hashlib.sha256(b).hexdigest()
    data=json.loads(before);r=json.loads((out/'independent128.json').read_text(encoding='utf8'))
    assert data['schema']=='native-review-status-v3' and data['targets']=={'net_per29_gt':100}
    measured=lambda arm:dict(confirmed_games=128,net=sum(x[arm]['net_score'] for x in r['rows']),
        hu_games=sum(x[arm]['hu'] for x in r['rows']),fire_games=sum(x[arm]['dealin'] for x in r['rows']))
    data['updated_at']=datetime.now().astimezone().isoformat(timespec='seconds')
    data['candidate'].update(name='已接入：人工胡／过辅助建议（总收益目标未达）',status='rejected',evidence_scope='whole_game',metrics=measured('candidate'),
        summary='本次已接入人工胡／过辅助建议。同批独立128局原策略−147分、新建议−132分，少亏15分；每29局改善约3.40分，整体仍亏损。3局改变选择：一局分数相同，另两局分别改善5分、10分。证据仍有限，实战改善待检验，净收益100分目标未达到。\n用户确认的两条规则已纳入：过胡后、下次摸牌前，更高番仍可胡；当前点过同时放弃胡、碰、杠。此前允许过胡后再碰杠的模拟已保留为对照，不用于本次建议模型。\n本次正确规则下已完成192手训练、91个接炮机会、546条完整终局续局。下方结构化64手计数是此前路线训练批次；本次胡／过计数以本段为准。\n本次只增加人工辅助建议与说明，原合法胡牌及确认胡／确认过按钮保留，不自动替您点过；其他自动出牌沿用原策略。适用亲友房178644及完整已核验房规，原设置1/0.6/6、自动打法、RL关闭、人工胡牌，需从本局开局开始记录；其他情况保留原建议。\n启动器已接入新服务，机器人可执行文件保持原版。本次不启动新训练。历史真实29局−108分及既有真实记录保持原口径。')
    data['paired']={'baseline':measured('baseline'),'ci95_per_game':r['summary']['paired_net_ci95']}
    data['training']['profile']='旧路线批次1/0.6/6；本次胡过192手见详细说明'
    data['source_metadata'].update(manual_advice_enabled=True,automatic_actions_changed=False,
        latest_trial_source=r['source'],latest_trial_result_sha256=sha((out/'independent128.json').read_bytes()),
        manual_advice_training={'hands':192,'ron_roots':91,'terminal_branches':546},new_model_enabled='manual_advice_only')
    views=build_review_views(data);assert '-29.91' in views['overview'] and '192' in views['details']
    staged=json.dumps(data,ensure_ascii=False,indent=2).encode('utf8');(out/'review_status.json').write_bytes(staged)
    backup=ROOT/'backups/manual-ron-advice-v1'/('review_status-'+sha(before)+'.json');backup.write_bytes(before)
    temporary=target.with_name('review_status.manual-cash.tmp')
    with temporary.open('xb') as f:f.write(staged)
    assert target.read_bytes()==before;os.replace(temporary,target)
    receipt={'report_sha256':sha(staged),'previous_report_sha256':sha(before),'manual_advice_enabled':True,'goal_met':False}
    (out/'report-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf8');print(json.dumps(receipt))

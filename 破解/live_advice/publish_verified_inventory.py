"""Publish the verified incremental-advice inventory without changing policy."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'native_ui'))
from native_review_panel import build_review_views


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    release = ROOT / 'artifacts/manual-ron-advice-v1'
    out = release / 'verified-inventory-20261117'
    out.mkdir(exist_ok=True)
    target = ROOT.parent / '解包/WeileMahjongBot/review_status.json'
    before = target.read_bytes()
    data = json.loads(before)
    sha = lambda value: hashlib.sha256(value).hexdigest()
    manifest = json.loads((release / 'manifest.json').read_text(encoding='utf8'))
    for name, expected in manifest['files'].items():
        assert sha((ROOT / name).read_bytes()) == expected, name
    first_path = release / 'independent128.json'
    second_path = ROOT / 'diagnostics/20261117-confirmed-hu-value/installed-confirmation-v1/result.json'
    first = json.loads(first_path.read_text(encoding='utf8'))
    second = json.loads(second_path.read_text(encoding='utf8'))
    assert first['valid'] and second['valid']
    assert len(first['rows']) == len(second['rows']) == 128
    assert not ({r['seed'] for r in first['rows']} & {r['seed'] for r in second['rows']})
    baseline1 = sum(r['baseline']['net_score'] for r in first['rows'])
    candidate1 = sum(r['candidate']['net_score'] for r in first['rows'])
    baseline2 = sum(r['baseline_net'] for r in second['rows'])
    candidate2 = sum(r['candidate_net'] for r in second['rows'])
    assert (baseline1, candidate1, baseline2, candidate2) == (-147, -132, -124, -122)
    assert data['schema'] == 'native-review-status-v3'
    assert data['targets'] == {'net_per29_gt': 100}
    historical = data['historical'].copy()
    live = data['new_live']
    data['updated_at'] = datetime.now().astimezone().isoformat(timespec='seconds')
    data['candidate']['summary'] = (
        '已接入的收益改善只有一项：人工胡／过净分辅助建议。第一批独立128局，原策略−147分、新建议−132分，少亏15分；第二批预先登记的128局确认，原策略−124分、新建议−122分，少亏2分。'
        '合计256局原策略−271分、新建议−254分，改善17分；按29局折算，−30.70分→−28.77分，改善约1.93分。整体仍亏损，实战收益未证明，净收益100分目标未达。\n'
        '第二批使用冻结模型、原始牌墙的完整终局续局重建；不使用三种牌序平均分冒充整局得分。下方结构化成绩和胡／点炮率仍为第一批128局，第二批未补造缺失的事件统计。\n'
        '建议在当前合法接炮机会，比较现在胡与继续打的模拟净分；胡／过仍由您确认。已纳入规则：过胡后下次摸牌前加番可再胡；当前点过一起放弃胡、碰、杠。未见张包含对手暗手，不能直接当作摸到概率。\n'
        '适用已核验亲友房178644及完整匹配房规，设置1/0.6/6、自动打法、RL关闭、人工胡牌；需要从本局开局开始记录。其他房间、配置和历史不足时沿用原建议。当前服务版本c79502479d76f5df已加载。\n'
        '未接入：整套大牌路线线性版128局+201→+47、分组版+91→+65；连续局部评分+60→−771、单次局部评分−171→−248。清一色完成后交回原策略的训练配对仅合计+7，尚无独立整局改善证明。\n'
        '胡／过数据累计448手、214个接炮决策根、1284条完整终局续局；当前已安装模型仍由原192手拟合，新增256手没有直接替换模型。下方64手计数是旧路线训练批次。历史实际29局−108分和既有实战记录保持原口径。'
    )
    assert len(data['candidate']['summary']) <= 2000
    data['source_metadata']['verified_incremental_inventory'] = {
        'release_revision': manifest['release_revision'],
        'batches': [dict(games=128, baseline=baseline1, candidate=candidate1,
                         result_sha256=sha(first_path.read_bytes())),
                    dict(games=128, baseline=baseline2, candidate=candidate2,
                         result_sha256=sha(second_path.read_bytes()))],
        'pooled_games': 256, 'pooled_baseline': -271, 'pooled_candidate': -254,
        'paired_gain': 17, 'gain_per29': 17 * 29 / 256,
        'automatic_actions_changed': False, 'real_room_profit_proven': False,
        'goal_met': False,
    }
    views = build_review_views(data)
    assert '少亏2分' in views['details'] and '改善17分' in views['details']
    assert data['historical'] == historical and data['new_live'] == live
    staged = json.dumps(data, ensure_ascii=False, indent=2).encode('utf8')
    (out / 'review_status.json').write_bytes(staged)
    (out / 'rendered-report.txt').write_text(views['report'], encoding='utf8')
    receipt = dict(published=False, source_files_verified=len(manifest['files']),
                   report_sha256=sha(staged), previous_report_sha256=sha(before),
                   release_revision=manifest['release_revision'],
                   automatic_actions_changed=False, net_goal_met=False)
    if args.publish:
        backup = ROOT / 'backups/manual-ron-advice-v1' / ('review_status-' + sha(before) + '.json')
        if not backup.exists():
            backup.write_bytes(before)
        temporary = target.with_name('review_status.verified-inventory.tmp')
        with temporary.open('xb') as stream:
            stream.write(staged)
        assert target.read_bytes() == before
        os.replace(temporary, target)
        assert target.read_bytes() == staged
        receipt['published'] = True
    (out / ('publish-receipt.json' if args.publish else 'stage-receipt.json')).write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()

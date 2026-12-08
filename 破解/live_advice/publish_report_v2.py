"""Stage and optionally publish the cash-advice applicability update."""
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
    release = ROOT / 'artifacts/manual-ron-advice-v2'
    manifest = json.loads((release / 'manifest.json').read_text(encoding='utf8'))
    target = ROOT.parent / '解包/WeileMahjongBot/review_status.json'
    before = target.read_bytes()
    data = json.loads(before)
    assert data['schema'] == 'native-review-status-v3'
    lines = data['candidate']['summary'].splitlines()
    changed = False
    for index, line in enumerate(lines):
        if line.startswith(('适用已核验亲友房178644', '接入适配版本')):
            lines[index] = (
                '接入适配版本' + manifest['release_revision'] + '修复牌河恢复来牌后被清空的问题，'
                '相同完整房规可跨房间提供辅助建议，已完成换牌的开关不影响接炮建议。'
                '界面增加每次建议的生效状态和具体差异。'
                '今晚16局1325条请求均开启查花猪限制，模型训练配置关闭该项。'
                '797条请求的追大档位也不同。今晚配置的收益建议仍待规则与续局验证。'
                '本次更新复用原模型，历史256局改善17分属于原模型成绩。'
            )
            changed = True
    assert changed, 'Expected applicability paragraph missing'
    data['candidate']['summary'] = '\n'.join(lines)
    assert len(data['candidate']['summary']) <= 2000
    data['updated_at'] = datetime.now().astimezone().isoformat(timespec='seconds')
    data['source_metadata']['cash_advice_v2'] = {
        'release_revision': manifest['release_revision'],
        'model_changed': False,
        'historical_replay_requests': 1325,
        'historical_rule_mismatch_requests': 1325,
        'unverified_rule_fields': ['byChaHuaZhuXianZhi'],
        'real_room_profit_proven': False,
        'training_started': False,
    }
    views = build_review_views(data)
    assert manifest['release_revision'] in views['details']
    staged = json.dumps(data, ensure_ascii=False, indent=2).encode('utf8')
    (release / 'review_status.json').write_bytes(staged)
    (release / 'rendered-report.txt').write_text(views['report'], encoding='utf8')
    sha = lambda value: hashlib.sha256(value).hexdigest()
    receipt = {'published': False, 'report_sha256': sha(staged),
               'previous_report_sha256': sha(before), 'release_revision': manifest['release_revision']}
    if args.publish:
        backup = ROOT / 'backups/manual-ron-advice-v2' / ('review_status-' + sha(before) + '.json')
        if not backup.exists():
            backup.write_bytes(before)
        temporary = target.with_name('review_status.cash-v2.tmp')
        with temporary.open('xb') as stream:
            stream.write(staged)
        assert target.read_bytes() == before, 'Report changed during publication'
        os.replace(temporary, target)
        assert target.read_bytes() == staged
        receipt['published'] = True
    (release / ('publish-receipt.json' if args.publish else 'stage-receipt.json')).write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()

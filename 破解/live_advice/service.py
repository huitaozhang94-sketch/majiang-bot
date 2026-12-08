"""Original local service with an independently verified manual-advice overlay."""
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'srv'),str(ROOT/'engine'),str(ROOT)]
import license_server as server
import decider


def install():
    folder=ROOT/'artifacts/manual-ron-advice-v1';status={'enabled':False,'automatic_actions_changed':False}
    try:
        manifest=json.loads((folder/'manifest.json').read_text(encoding='utf8'))
        for name,value in manifest['files'].items():
            if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=value:raise ValueError('source mismatch: '+name)
        model=json.loads((folder/'model.json').read_text(encoding='utf8'))
        from live_advice.adapter import ManualCashAdvice
        decider.decide_state=ManualCashAdvice(decider.decide_state,model,manifest['producer_source'],decider)
        status.update(enabled=True,revision=manifest['release_revision'],scope='已核验亲友房178644；原设置1/0.6/6；人工胡牌；从本局开局开始记录',
            paired_net_improvement=15,validation_games=128,absolute_goal_met=False)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        status['reason']=str(exc)
    previous=server.Handler.do_GET
    def health(self):
        if server.urlparse(self.path).path in ('/health','/'):
            self._send({'ok':1,'status':'healthy','revision':server.REVISION,'manual_win_cash_advice':status})
        else:previous(self)
    server.Handler.do_GET=health
    return status


if __name__=='__main__':
    print(json.dumps({'manual_win_cash_advice':install()},ensure_ascii=False),flush=True)
    server.main()

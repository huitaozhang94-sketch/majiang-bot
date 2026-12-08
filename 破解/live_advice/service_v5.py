"""Installed own-turn strategy with an explicit manual flush contract."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from live_advice import service_v4 as previous
from live_advice import strict_manual_flush as manual


def install():
    status=previous.install()
    previous.decider.MS=manual
    revision=hashlib.sha256(Path(manual.__file__).read_bytes()).hexdigest()[:16]
    previous.server.REVISION+='+manual-flush-'+revision
    original_send=previous.server.Handler._send
    def send(handler,obj,code=200):
        if isinstance(obj,dict) and obj.get('status')=='healthy':
            obj=dict(obj,manual_flush_contract=dict(enabled=True,version=manual.VERSION,
                revision=revision,base_source_sha256=manual.SOURCE_SHA256,
                risk_may_override_target_clearance=False,human_win_confirmation_unchanged=True))
        return original_send(handler,obj,code)
    previous.server.Handler._send=send
    return status


if __name__=='__main__':
    print(json.dumps(dict(own_turn_cash_model=install(),manual_flush_contract=manual.VERSION),ensure_ascii=False),flush=True)
    previous.server.main()

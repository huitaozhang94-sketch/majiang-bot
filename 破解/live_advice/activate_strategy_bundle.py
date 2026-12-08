"""Activate the verified local gameplay bundle and recover on any failed check."""
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep, time
from urllib.request import ProxyHandler, Request, build_opener

import psutil


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'runtime'
ENTRY = ROOT / 'live_advice/strategy_endpoint.py'
POINTER = RUNTIME / 'active-strategy.json'
EVIDENCE = ROOT / 'diagnostics/20261119-strategy-integration'
CANDIDATE = RUNTIME / 'mj-study-preview-d60eee16e0bd'
RECOVERY = RUNTIME / 'mj-lack-preview'
RECOVERY_REVISION = 'e81dd878b541d475+own-fcac7ce0bdbae416+manual-flush-012875720db582db+flush-pool-e071296edfab6828'
PREVIOUS_REVISION = 'e81dd878b541d475+own-fcac7ce0bdbae416+manual-flush-012875720db582db+flush-pool-a6a9a664a61bb26d'
ANCHOR_FILES = ('artifacts/evening-own-turn-v1/manifest.json', 'live_advice/strategy_endpoint.py',
                'live_advice/service_v6.py', 'live_advice/ron_outcome_advice.py',
                'live_advice/lack_stock_bounds.py', 'live_advice/lack_stock_advice.py')
UNCHANGED_FILES = ('launch_robot_v2.py', 'srv/license_server.py')
OPENER = build_opener(ProxyHandler({}))


def hashed(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, item):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(item, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    temp.replace(path)


def selected(bundle, revision):
    paths = {p for p in ANCHOR_FILES if (bundle/p).is_file()}
    if (bundle/'live_advice/study_advice.py').is_file():
        paths.add('live_advice/study_advice.py')
    return dict(schema='local-strategy-bundle-v1', bundle=bundle.name, revision=revision,
                files={p:hashed(bundle/p) for p in sorted(paths)})


def health():
    with OPENER.open('http://127.0.0.1:8102/health', timeout=2) as response:
        return json.load(response)


def listener():
    deadline = monotonic() + 2
    while monotonic() < deadline:
        matches = {c.pid for c in psutil.net_connections('tcp') if c.laddr and c.laddr.port==8102
                   and c.laddr.ip=='127.0.0.1' and not c.raddr and c.pid and c.pid > 0
                   and c.status in (psutil.CONN_LISTEN, psutil.CONN_NONE)}
        if len(matches)==1:
            return matches.pop()
        sleep(.15)
    raise RuntimeError('Could not identify exactly one loopback strategy listener')


def check_idle(*, allow_finished_table=False):
    for process in psutil.process_iter(['name']):
        name = (process.info['name'] or '').lower()
        if any(part in name for part in ('麻将','mahjong','weilebot')):
            log=ROOT/'runtime/normal-login/logs/weile-bot.log'
            if not allow_finished_table or name!='weilemahjongbot.exe' or not log.is_file():
                raise RuntimeError('Mahjong client is open, so the strategy has not been switched')
            with log.open('rb') as stream:
                stream.seek(max(0,log.stat().st_size-4_000_000))
                text=stream.read().decode('utf8',errors='replace')
            end=text.rfind('[GameStats] 本局结束:')
            if end<0 or end<text.rfind('[GameStats] 开始记录本局统计'):
                raise RuntimeError('Mahjong client has not recorded the latest round ending')
    if any(c.laddr and c.laddr.port==8102 and c.raddr and c.status==psutil.CONN_ESTABLISHED
           for c in psutil.net_connections('tcp')):
        raise RuntimeError('Gameplay endpoint still has an established client connection')
    folders = (ROOT/'srv/decide_log', CANDIDATE/'srv/decide_log', RECOVERY/'srv/decide_log')
    for folder in folders:
        for path in folder.glob('decide_*.jsonl'):
            if time()-path.stat().st_mtime>90:
                continue
            with path.open('rb') as log:
                offset = max(0,path.stat().st_size-2_000_000)
                log.seek(offset)
                for raw in log.read().splitlines()[bool(offset):]:
                    if not raw:
                        continue
                    row = json.loads(raw)
                    if row.get('kind')=='game' and time()-datetime.fromisoformat(row['ts']).timestamp()<90:
                        raise RuntimeError('Recent live gameplay was recorded; current service was kept')


def start(name, expected):
    with (EVIDENCE/f'{name}.stdout.log').open('ab') as out, (EVIDENCE/f'{name}.stderr.log').open('ab') as err:
        proc = subprocess.Popen([sys.executable,'-B',str(ENTRY),'--port','8102'], cwd=ROOT,
                                stdout=out,stderr=err,
                                env=dict(os.environ,PYTHONIOENCODING='utf8'),
                                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        deadline = monotonic()+18
        while monotonic()<deadline:
            if proc.poll() is not None:
                raise RuntimeError(f'{name} process exited during startup')
            try:
                response=health()
                if response.get('status')=='healthy' and response.get('revision')==expected and listener()==proc.pid:
                    return proc,response
            except (OSError,RuntimeError):
                pass
            sleep(.25)
        raise RuntimeError(f'{name} did not expose the expected revision')
    except BaseException:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=7)
        raise


def check_gameplay():
    cases=[]
    with (ROOT/'srv/decide_log/decide_20261118.jsonl').open(encoding='utf8') as log:
        for number,raw in enumerate(log,1):
            if number not in (2182,2340):
                continue
            sample=json.loads(raw)
            body=sample['body']
            body.pop('device_id',None)
            body['diagnostic']=True
            request=Request('http://127.0.0.1:8102/decide_state',json.dumps(body).encode(),
                            {'Content-Type':'application/json'})
            with OPENER.open(request,timeout=6) as response:
                result=json.load(response)
            if 'error' in result or result['action_type']!=sample['response']['action_type']:
                raise RuntimeError(f'Production gameplay replay diverged at sample {number}')
            displayed=False
            if number==2340:
                note=result['analysis']['ron_outcome_estimate']['actual_payer_comparison']
                displayed=note['human_confirmation_required'] is True
                if not displayed:
                    raise RuntimeError('Human confirmation or payer preview could not be verified')
            cases.append(dict(line=number,action=result['action_type'],payer_preview=displayed))
            if number==2340:
                break
    if len(cases)!=2:
        raise RuntimeError('Production gameplay replay did not cover both fixtures')
    return cases


def activate():
    wanted=json.loads((EVIDENCE/'verification.json').read_bytes())['revision']
    before=health()
    if before['revision']==wanted:
        print('Verified already active',wanted)
        return
    if before['revision']!=PREVIOUS_REVISION:
        raise RuntimeError('Unexpected current strategy revision; nothing was stopped')
    old=psutil.Process(listener())
    old_birth=old.create_time()
    if not any(Path(arg).resolve()==ENTRY for arg in old.cmdline() if arg.endswith('strategy_endpoint.py')):
        raise RuntimeError('Listener is not the desktop strategy service')
    check_idle()
    originals={p:hashed(ROOT/p) for p in UNCHANGED_FILES}
    next_pointer=selected(CANDIDATE,wanted)
    fallback=selected(RECOVERY,RECOVERY_REVISION)
    write(EVIDENCE/'rollback-strategy.json',fallback)
    if POINTER.exists():
        write(EVIDENCE/'previous-strategy-pointer.json',json.loads(POINTER.read_bytes()))
    replacement=None
    write(POINTER,next_pointer)
    try:
        if listener()!=old.pid or old.create_time()!=old_birth:
            raise RuntimeError('Listener changed during verification')
        old.terminate()
        old.wait(timeout=10)
        replacement,after=start('production-study',wanted)
        if after['study_comparisons']['automatic_override'] is not False:
            raise RuntimeError('Comparison mode did not retain the verified execution boundary')
        cases=check_gameplay()
        if any(hashed(ROOT/p)!=h for p,h in originals.items()):
            raise RuntimeError('Launcher or authorization dependency changed concurrently')
    except BaseException as error:
        if replacement is not None and replacement.poll() is None:
            replacement.terminate()
            replacement.wait(timeout=7)
        write(POINTER,fallback)
        if not old.is_running():
            start('production-recovery',RECOVERY_REVISION)
        raise RuntimeError('Activation rejected; verified recovery bundle was selected') from error
    receipt=dict(production_changed=True,before=before['revision'],after=after['revision'],
                 pid=replacement.pid,port=8102,bundle=CANDIDATE.name,confirmed_at=datetime.now().astimezone().isoformat(),
                 gameplay_replays=cases,study_comparisons=after['study_comparisons'],
                 launcher_and_authorization_files_unchanged=True,live_room_replayed=False)
    write(EVIDENCE/'production-installation.json',receipt)
    print(json.dumps(receipt,ensure_ascii=False),flush=True)


if __name__=='__main__':
    lock=RUNTIME/'strategy-activation.lock'
    with lock.open('x',encoding='utf8'):
        pass
    try:
        activate()
    finally:
        lock.unlink()

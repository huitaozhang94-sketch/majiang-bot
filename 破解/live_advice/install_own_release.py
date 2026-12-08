"""Activate an audited own-turn increment while the native robot is idle."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

import psutil

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'artifacts/evening-own-turn-v1'
TARGET = ROOT.parent / '解包/WeileMahjongBot/WeileMahjongBot.exe'
from live_advice.evening_own_release import sha, verify_bundle


def health():
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open('http://127.0.0.1:8100/health', timeout=2) as reply:
        return json.load(reply)


def wait_health(process, revision):
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError('Backend exited during startup')
        try:
            payload = health()
            if payload.get('ok') == 1 and payload.get('revision') == revision:
                return payload
        except OSError:
            pass
        time.sleep(.25)
    raise RuntimeError('Backend health revision was not confirmed')


def start(arguments):
    with (FOLDER / 'service.stdout.log').open('ab') as output, (FOLDER / 'service.stderr.log').open('ab') as error:
        return subprocess.Popen(arguments, cwd=ROOT, stdout=output, stderr=error,
                                env=dict(os.environ, PYTHONIOENCODING='utf8'),
                                creationflags=subprocess.CREATE_NO_WINDOW)


def has_service_port(connections):
    # This Windows host reports bound listening sockets as CONN_NONE.
    # Combine that socket evidence with the installed PID, command and health
    # revision checks below rather than interpreting status alone as identity.
    return any(connection.laddr.port == 8100 and not connection.raddr
               and connection.status in (psutil.CONN_LISTEN, psutil.CONN_NONE)
               for connection in connections)


def main():
    if (FOLDER / 'installation-receipt.json').exists():
        raise ValueError('Own-turn increment is already installed')
    manifest, _ = verify_bundle(ROOT, FOLDER, staged=True)
    launcher = ROOT / 'launch_robot.py'
    if sha(launcher) != manifest['previous_launcher_sha256']:
        raise ValueError('Installed launcher changed')
    preflight = subprocess.run([sys.executable, '-B', '-c',
                                'from live_advice.service_v4 import install; print(install(staged=True))'],
                               cwd=ROOT, capture_output=True, text=True, encoding='utf8', timeout=45,
                               env=dict(os.environ, PYTHONIOENCODING='utf8'))
    if preflight.returncode:
        raise RuntimeError(preflight.stdout + preflight.stderr)
    robots = [p for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower() == TARGET.name.lower()
              and Path(p.exe()).resolve() == TARGET.resolve()]
    if len(robots) != 1:
        raise ValueError('Exactly one installed robot required')
    robot = robots[0]
    log = TARGET.parent / 'logs/weile-bot.log'
    if time.time() - log.stat().st_mtime > 30:
        raise ValueError('Robot idle evidence is stale')
    with log.open('rb') as stream:
        stream.seek(max(0, log.stat().st_size - 12000))
        tail = stream.read().decode('utf8', errors='replace').splitlines()[-10:]
    if not any('游戏窗口未找到' in line for line in tail):
        raise ValueError('Robot is not confirmed idle')
    old_health = health()
    old_revision = old_health['revision']
    if '+evening-' not in old_revision:
        raise ValueError('Expected evening backend revision required')
    services = []
    for process in psutil.process_iter(['name', 'cmdline']):
        args = process.info['cmdline'] or []
        if any(arg.replace('\\', '/').endswith('live_advice/service_v3.py') for arg in args):
            services.append(process)
    if len(services) != 1:
        raise ValueError('Exactly one original backend required')
    service = services[0]
    args = service.cmdline()
    before_created = service.create_time()
    previous_receipt = json.loads((ROOT / 'artifacts/evening-corrections-v1/installation-receipt.json').read_text(encoding='utf-8-sig'))
    if (service.pid != previous_receipt['service_pid']
            or Path(service.exe()).resolve() != Path(sys.executable).resolve()
            or args[-2:] != ['--port', '8100']):
        raise ValueError('Installed backend process identity differs')
    if not has_service_port(service.net_connections(kind='tcp')):
        raise ValueError('Original backend does not own the live listening port')
    previous_launcher = launcher.read_bytes()
    (FOLDER / 'launcher.before.py').write_bytes(previous_launcher)
    native_before = dict(pid=robot.pid, created=robot.create_time(), sha256=sha(TARGET))
    service.terminate()
    service.wait(timeout=15)
    replacement = None
    try:
        temporary = launcher.with_suffix('.own-release.tmp')
        temporary.write_bytes((FOLDER / 'launcher.next.py').read_bytes())
        os.replace(temporary, launcher)
        verify_bundle(ROOT, FOLDER)
        new_args = [str(ROOT / 'live_advice/service_v4.py') if arg.replace('\\', '/').endswith('live_advice/service_v3.py')
                    else arg for arg in args]
        replacement = start(new_args)
        expected_revision = old_revision.split('+evening-', 1)[0] + '+own-' + manifest['release_revision']
        payload = wait_health(replacement, expected_revision)
        receipt = dict(installed=True, time=datetime.now().astimezone().isoformat(),
                       revision=manifest['release_revision'], backend_pid=replacement.pid,
                       backend_created=psutil.Process(replacement.pid).create_time(),
                       previous_backend_pid=service.pid, previous_backend_created=before_created,
                       native_process_unchanged=robot.is_running() and robot.create_time() == native_before['created'],
                       native=native_before, launcher_sha256=sha(launcher), health=payload,
                       idle_log_tail=tail, actual_game_profit_proven=False,
                       paired_simulated_gain=manifest['paired_net_improvement'])
        (FOLDER / 'installation-receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
        print(json.dumps(receipt, ensure_ascii=True))
    except BaseException:
        if replacement is not None and replacement.poll() is None:
            replacement.terminate()
            replacement.wait(timeout=15)
        launcher.write_bytes(previous_launcher)
        restored = start(args)
        wait_health(restored, old_revision)
        raise


if __name__ == '__main__':
    main()

"""Opt-in integration check: restore an existing native panel via desktop link."""
import ctypes
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import launch_robot as L


def main(shortcut):
    desktop = L.WindowsDesktop()
    before = {p.pid for p in L.target_processes(desktop)}
    window = desktop.find_panel(before)
    assert window, 'Native panel must already be running'
    user = desktop.user
    user.IsWindowVisible.argtypes = [ctypes.c_void_p]
    user.IsIconic.argtypes = [ctypes.c_void_p]
    checks = []
    for mode, name in [(6, 'minimized'), (0, 'hidden')]:
        user.ShowWindow(window, mode)
        os.startfile(shortcut)
        os.startfile(shortcut)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if user.IsWindowVisible(window) and not user.IsIconic(window):
                break
            time.sleep(.25)
        assert user.IsWindowVisible(window) and not user.IsIconic(window), name + ' window not restored'
        time.sleep(1)
        after = {p.pid for p in L.target_processes(desktop)}
        assert before == after, 'Repeated shortcut unexpectedly restarted/spawned bot'
        checks.append(name + ' restored; original PID reused')
    assert desktop.healthy()
    print(json.dumps({'shortcut': shortcut, 'pid': sorted(before), 'window': window,
                      'checks': checks, 'service_healthy': True}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1])

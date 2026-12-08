"""Audit or repair only the bot's desktop and existing taskbar shortcuts.

Default is read-only. --apply backs up every changed shortcut before writing.
Does not launch applications, restart Explorer, or modify activation behavior.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess

import win32com.client
from win32com.propsys import propsys, pscon

from launch_robot_v2 import HERE, BOT_EXE, PANEL_TITLE, TASKBAR_APP_ID, same_path


def properties(path):
    store = propsys.SHGetPropertyStoreFromParsingName(str(path), None, 0, propsys.IID_IPropertyStore)
    return {name: store.GetValue(getattr(pscon, 'PKEY_AppUserModel_' + name)).GetValue()
            for name in ('ID', 'RelaunchCommand', 'RelaunchDisplayNameResource')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    shell = win32com.client.Dispatch('WScript.Shell')
    desktop = Path(shell.SpecialFolders('Desktop')) / (PANEL_TITLE + '.lnk')
    if not desktop.is_file():
        raise RuntimeError('Existing desktop launcher shortcut is missing')
    source = shell.CreateShortcut(str(desktop))
    if (Path(source.TargetPath).name.lower() != 'pythonw.exe'
            or not same_path(source.Arguments.strip('"'), HERE / 'launch_robot_v2.py')):
        raise RuntimeError('Desktop shortcut does not match the reviewed unified launcher')
    target, arguments = source.TargetPath, source.Arguments
    relaunch = subprocess.list2cmdline([target, str(HERE / 'launch_robot_v2.py')])
    previous_bot = HERE.parent / '解包' / 'WeileMahjongBot' / 'WeileMahjongBot.exe'
    pin_dir = Path(os.environ['APPDATA']) / 'Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar'
    paths = [desktop]
    for path in pin_dir.glob('*.lnk'):
        link = shell.CreateShortcut(str(path))
        if (same_path(link.TargetPath, BOT_EXE) or same_path(link.TargetPath, previous_bot)
                or (same_path(link.TargetPath, target)
                    and any(same_path(link.Arguments.strip('"'), HERE / name)
                            for name in ('launch_robot_v2.py', 'launch_robot.py')))):
            paths.append(path)
    backup_dir = HERE / 'backups' / ('taskbar-entry-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    report = []
    for index, path in enumerate(paths):
        link = shell.CreateShortcut(str(path))
        before = dict(target=link.TargetPath, arguments=link.Arguments,
                      working_directory=link.WorkingDirectory, properties=properties(path))
        if args.apply:
            backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup_dir / (str(index) + '-' + path.name))
            link.TargetPath, link.Arguments = target, arguments
            link.WorkingDirectory = str(HERE)
            link.IconLocation = str(HERE / 'mahjong.ico') + ',0'
            link.Description = '打开或恢复麻将AI控制面板'
            link.Save()
            store = propsys.SHGetPropertyStoreFromParsingName(str(path), None, 2, propsys.IID_IPropertyStore)
            store.SetValue(pscon.PKEY_AppUserModel_RelaunchCommand, propsys.PROPVARIANTType(relaunch))
            store.SetValue(pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, propsys.PROPVARIANTType(PANEL_TITLE))
            store.SetValue(pscon.PKEY_AppUserModel_ID, propsys.PROPVARIANTType(TASKBAR_APP_ID))
            store.Commit()
            del store
            link = shell.CreateShortcut(str(path))
            saved = properties(path)
            if not (same_path(link.TargetPath, target) and link.Arguments == arguments
                    and same_path(link.WorkingDirectory, HERE)
                    and saved['ID'] == TASKBAR_APP_ID and saved['RelaunchCommand'] == relaunch):
                raise RuntimeError('Shortcut readback failed: ' + str(path))
        report.append(dict(path=str(path), before=before, after=dict(
            target=link.TargetPath, arguments=link.Arguments,
            working_directory=link.WorkingDirectory, properties=properties(path))))
    result = dict(applied=args.apply, backup=str(backup_dir) if args.apply else None, shortcuts=report)
    if args.apply:
        (backup_dir / 'manifest.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

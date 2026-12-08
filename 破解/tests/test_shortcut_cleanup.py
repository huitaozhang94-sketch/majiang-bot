"""Run the shortcut installer against a fake Windows shell and real temp files."""
import json
from pathlib import Path
import shutil
import subprocess


def test_installer_keeps_one_launch_route_without_recreating_retired_aliases(tmp_path):
    root = tmp_path / 'project'
    program = root / '破解'
    program.mkdir(parents=True)
    legacy = root / '解包/WeileMahjongBot'
    legacy.mkdir(parents=True)
    installer = program / 'install_shortcut.ps1'
    shutil.copyfile(Path(__file__).resolve().parents[1] / 'install_shortcut.ps1', installer)
    (program / 'launch_robot_v2.py').touch()
    pin = root / 'pin.lnk'
    pin.touch()
    harness = tmp_path / 'shell-harness.ps1'
    harness.write_text(r'''
param([string]$taskFixtureRoot)
$ErrorActionPreference='Stop'
$global:shortcutCleanupFixtureRoot=$taskFixtureRoot
$global:shortcutCleanupSaved=[Collections.Generic.List[object]]::new()
$global:shortcutCleanupShell=[pscustomobject]@{}
$global:shortcutCleanupShell | Add-Member ScriptMethod CreateShortcut {
    param($path)
    $link=[pscustomobject]@{FullName=$path;TargetPath='D:\Old\WeileMahjongBot.exe';
        Arguments='';WorkingDirectory='D:\Old';IconLocation='';Description='';WindowStyle=1}
    $link | Add-Member ScriptMethod Save {
        $global:shortcutCleanupSaved.Add([pscustomobject]@{path=$this.FullName;target=$this.TargetPath;
            arguments=$this.Arguments;working=$this.WorkingDirectory})
    }
    return $link
}
function New-Object { param([string]$ComObject)
    if($ComObject -ne 'WScript.Shell'){throw 'Unexpected COM request'}
    return $global:shortcutCleanupShell
}
function Test-Path { param([string]$LiteralPath)
    if($LiteralPath -like '*pythonw.exe'){return $true}
    if($LiteralPath.StartsWith($global:shortcutCleanupFixtureRoot)){
        return Microsoft.PowerShell.Management\Test-Path -LiteralPath $LiteralPath
    }
    return $false
}
function Get-ChildItem { param([string]$LiteralPath,[string]$Filter,$ErrorAction)
    return [pscustomobject]@{Name='WeileMahjongBot.lnk';BaseName='WeileMahjongBot';
        FullName=(Join-Path $global:shortcutCleanupFixtureRoot 'pin.lnk')}
}
& (Join-Path $taskFixtureRoot '破解/install_shortcut.ps1')
$global:shortcutCleanupSaved | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $taskFixtureRoot 'saved.json') -Encoding utf8
''', encoding='utf-8-sig')
    powershell = shutil.which('pwsh.exe') or str(Path.home() /
        '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/powershell/pwsh.exe')
    result = subprocess.run([powershell, '-NoProfile', '-File', str(harness), str(root)],
                            capture_output=True, text=True, errors='replace', timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not list(legacy.glob('*.bat')), 'retired launcher aliases must not be recreated'
    links = json.loads((root / 'saved.json').read_text(encoding='utf-8-sig'))
    assert links
    assert all(Path(link['target']).name == 'pythonw.exe' for link in links)
    assert all(link['arguments'] == '"' + str(program / 'launch_robot_v2.py') + '"' for link in links)
    assert all(link['working'] == str(program) for link in links)

